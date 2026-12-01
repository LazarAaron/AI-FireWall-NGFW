import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { WS_URL, getHealth, getStreamState, resetStream } from '../services/api.js';
import {
  MAX_LIVE_HISTORY,
  appendBoundedEvent,
  computeReconnectDelayMs,
  computeSessionStats,
  isValidSimulationState,
  parseLiveMonitorMessage,
} from '../utils/liveMonitorUtils.js';

const MAX_WS_RECONNECT_ATTEMPTS = 8;

const LiveMonitorContext = createContext(null);

export function LiveMonitorProvider({ children, wsUrl = WS_URL, maxHistory = MAX_LIVE_HISTORY }) {
  const [healthState, setHealthState] = useState({
    loading: true,
    connectionStatus: 'loading',
    health: null,
    error: null,
    lastUpdated: null,
  });
  const [simulationState, setSimulationStateSafe] = useState(null);
  const [syncing, setSyncing] = useState(false);
  const [syncError, setSyncError] = useState(null);

  const [wsConnectionState, setWsConnectionState] = useState('connecting');
  const [wsError, setWsError] = useState(null);
  const [events, setEvents] = useState([]);
  const [bufferedEvents, setBufferedEvents] = useState([]);
  const [autoScrollPaused, setAutoScrollPaused] = useState(false);
  const [malformedCount, setMalformedCount] = useState(0);

  const autoScrollPausedRef = useRef(autoScrollPaused);
  const socketRef = useRef(null);
  const reconnectTimerRef = useRef(null);
  const intentionalCloseRef = useRef(false);
  const attemptRef = useRef(0);
  const hasConnectedOnceRef = useRef(false);
  const syncInFlightRef = useRef(false);
  const resetCutoffIsoRef = useRef(null);
  const mountedRef = useRef(true);

  const setSimulationState = useCallback((nextState) => {
    if (isValidSimulationState(nextState)) {
      setSimulationStateSafe(nextState);
    }
  }, []);

  const refreshSystemState = useCallback(async (signal) => {
    setHealthState((prev) => ({ ...prev, loading: true }));
    try {
      const [healthData, streamData] = await Promise.all([
        getHealth(signal),
        getStreamState(signal),
      ]);
      if (!mountedRef.current) return;
      setHealthState({
        loading: false,
        connectionStatus: healthData?.status === 'ok' ? 'ok' : 'degraded',
        health: healthData,
        error: null,
        lastUpdated: new Date().toISOString(),
      });
      if (isValidSimulationState(streamData)) {
        setSimulationStateSafe(streamData);
      }
      setSyncError(null);
    } catch (err) {
      if (err?.name === 'AbortError' || !mountedRef.current) return;
      setHealthState((prev) => ({
        ...prev,
        loading: false,
        connectionStatus: 'error',
        error: err,
        lastUpdated: new Date().toISOString(),
      }));
    }
  }, []);

  const syncStreamState = useCallback(async (signal) => {
    if (syncInFlightRef.current) return null;
    syncInFlightRef.current = true;
    setSyncing(true);
    setSyncError(null);
    try {
      const data = await getStreamState(signal);
      if (!isValidSimulationState(data)) {
        throw new Error('Backend returned an invalid stream state payload.');
      }
      if (!mountedRef.current) return data;
      setSimulationStateSafe(data);
      return data;
    } catch (err) {
      if (err?.name === 'AbortError') return null;
      if (mountedRef.current) {
        setSyncError(err instanceof Error ? err : new Error(String(err)));
      }
      return null;
    } finally {
      syncInFlightRef.current = false;
      if (mountedRef.current) {
        setSyncing(false);
      }
    }
  }, []);

  const resetReplay = useCallback(async (signal) => {
    const cutoff = new Date().toISOString();
    const next = await resetStream(signal);
    if (!isValidSimulationState(next)) {
      throw new Error('Backend returned an invalid stream state after reset.');
    }
    if (!mountedRef.current) return next;
    resetCutoffIsoRef.current = cutoff;
    setEvents([]);
    setBufferedEvents([]);
    setSyncError(null);
    setSimulationStateSafe(next);
    return next;
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    const controller = new AbortController();
    refreshSystemState(controller.signal);
    return () => {
      mountedRef.current = false;
      controller.abort();
    };
  }, [refreshSystemState]);

  useEffect(() => {
    autoScrollPausedRef.current = autoScrollPaused;
    if (!autoScrollPaused && bufferedEvents.length > 0) {
      setEvents((prev) => {
        let next = prev;
        for (let i = bufferedEvents.length - 1; i >= 0; i -= 1) {
          next = appendBoundedEvent(next, bufferedEvents[i], maxHistory);
        }
        return next;
      });
      setBufferedEvents([]);
    }
  }, [autoScrollPaused, bufferedEvents, maxHistory]);

  const connect = useCallback(() => {
    if (intentionalCloseRef.current) return;
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }

    setWsConnectionState((prev) => (prev === 'reconnecting' ? 'reconnecting' : 'connecting'));

    let ws;
    try {
      ws = new WebSocket(wsUrl);
    } catch (err) {
      setWsConnectionState('error');
      setWsError(err?.message || 'Unable to initialize WebSocket connection.');
      return;
    }

    socketRef.current = ws;

    ws.onopen = () => {
      if (intentionalCloseRef.current) {
        ws.close(1000, 'Unmounted');
        return;
      }
      const isReconnect = hasConnectedOnceRef.current;
      hasConnectedOnceRef.current = true;
      attemptRef.current = 0;
      setWsError(null);
      setWsConnectionState('connected');

      if (isReconnect) {
        refreshSystemState();
      }
    };

    ws.onmessage = (event) => {
      const parsed = parseLiveMonitorMessage(event.data);
      if (!parsed) {
        setMalformedCount((c) => c + 1);
        return;
      }

      if (isValidSimulationState(parsed.simulation_state)) {
        setSimulationStateSafe(parsed.simulation_state);
      }

      if (parsed.type === 'flow_event') {
        const cutoff = resetCutoffIsoRef.current;
        if (cutoff && parsed.event?.timestamp && parsed.event.timestamp < cutoff) {
          return;
        }
        if (autoScrollPausedRef.current) {
          setBufferedEvents((prev) => appendBoundedEvent(prev, parsed, maxHistory));
        } else {
          setEvents((prev) => appendBoundedEvent(prev, parsed, maxHistory));
        }
      }
    };

    ws.onerror = () => {
      if (intentionalCloseRef.current) return;
      setWsError(`WebSocket error on ${wsUrl}`);
    };

    ws.onclose = () => {
      if (socketRef.current === ws) {
        socketRef.current = null;
      }
      if (intentionalCloseRef.current) {
        setWsConnectionState('disconnected');
        return;
      }

      if (attemptRef.current >= MAX_WS_RECONNECT_ATTEMPTS) {
        setWsConnectionState('error');
        setWsError(
          `WebSocket reconnect stopped after ${MAX_WS_RECONNECT_ATTEMPTS} attempts. Click Reconnect WS when backend is ready.`,
        );
        return;
      }

      const delay = computeReconnectDelayMs(attemptRef.current);
      attemptRef.current += 1;
      setWsConnectionState('reconnecting');
      reconnectTimerRef.current = setTimeout(() => {
        connect();
      }, delay);
    };
  }, [wsUrl, maxHistory, refreshSystemState]);

  useEffect(() => {
    intentionalCloseRef.current = false;
    connect();

    return () => {
      intentionalCloseRef.current = true;
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      const ws = socketRef.current;
      socketRef.current = null;
      if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
        ws.close(1000, 'Provider unmounted');
      }
    };
  }, [connect]);

  const clearHistory = useCallback(() => {
    setEvents([]);
    setBufferedEvents([]);
  }, []);

  const manualReconnect = useCallback(() => {
    intentionalCloseRef.current = false;
    attemptRef.current = 0;
    if (socketRef.current) {
      const existing = socketRef.current;
      socketRef.current = null;
      existing.close(1000, 'Manual reconnect');
    }
    connect();
  }, [connect]);

  const sessionStats = useMemo(() => computeSessionStats(events), [events]);

  const systemStatus = useMemo(
    () => ({
      ...healthState,
      streamState: simulationState || healthState.health?.simulator_state || null,
      refresh: () => refreshSystemState(),
    }),
    [healthState, simulationState, refreshSystemState],
  );

  const value = useMemo(
    () => ({
      systemStatus,
      simulationState,
      setSimulationState,
      syncStreamState,
      syncing,
      syncError,
      resetReplay,
      wsConnectionState,
      wsError,
      events,
      bufferedCount: bufferedEvents.length,
      autoScrollPaused,
      setAutoScrollPaused,
      malformedCount,
      sessionStats,
      clearHistory,
      manualReconnect,
      refreshSystemState,
    }),
    [
      systemStatus,
      simulationState,
      setSimulationState,
      syncStreamState,
      syncing,
      syncError,
      resetReplay,
      wsConnectionState,
      wsError,
      events,
      bufferedEvents.length,
      autoScrollPaused,
      malformedCount,
      sessionStats,
      clearHistory,
      manualReconnect,
      refreshSystemState,
    ],
  );

  return <LiveMonitorContext.Provider value={value}>{children}</LiveMonitorContext.Provider>;
}

export function useLiveMonitor() {
  const ctx = useContext(LiveMonitorContext);
  if (!ctx) {
    throw new Error('useLiveMonitor must be used within a LiveMonitorProvider');
  }
  return ctx;
}
