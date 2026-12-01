import { Component } from 'react';
import { AlertTriangle, RotateCcw } from 'lucide-react';
import { Button } from './Button';

export class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-[#F3F6FF] p-6">
          <div
            role="alert"
            className="w-full max-w-lg rounded-2xl border border-[#FECACA] bg-white p-6 shadow-md"
          >
            <div className="flex items-start gap-3">
              <AlertTriangle className="mt-0.5 h-6 w-6 shrink-0 text-[#DC2626]" aria-hidden="true" />
              <div>
                <h1 className="text-lg font-bold text-[#18243B]">
                  Unexpected UI Render Error
                </h1>
                <p className="mt-1 text-sm text-[#4C5D7A]">
                  {this.state.error?.message || 'An unexpected error occurred in the dashboard.'}
                </p>
                <div className="mt-4">
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={() => this.setState({ hasError: false, error: null })}
                  >
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    Recover View
                  </Button>
                </div>
              </div>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
