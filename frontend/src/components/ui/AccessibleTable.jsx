export function AccessibleTable({
  caption,
  columns,
  rows,
  rowKey,
  emptyMessage = 'No records available.',
}) {
  return (
    <div className="overflow-x-auto rounded-lg border border-[#DBE3F4]">
      <table className="min-w-full border-collapse text-left text-sm">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead className="bg-[#F3F6FF] text-xs font-semibold uppercase tracking-wider text-[#4C5D7A]">
          <tr>
            {columns.map((col) => (
              <th
                key={col.key}
                scope="col"
                className={`border-b border-[#DBE3F4] px-4 py-3 ${
                  col.align === 'right' ? 'text-right' : 'text-left'
                }`}
              >
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-[#EEF2FB] bg-white text-[#18243B]">
          {rows.length === 0 ? (
            <tr>
              <td
                colSpan={columns.length}
                className="px-4 py-6 text-center text-sm text-[#4C5D7A]"
              >
                {emptyMessage}
              </td>
            </tr>
          ) : (
            rows.map((row, idx) => (
              <tr
                key={rowKey ? rowKey(row, idx) : idx}
                className="transition-colors hover:bg-[#F8FAFF]"
              >
                {columns.map((col) => (
                  <td
                    key={col.key}
                    className={`px-4 py-2.5 ${
                      col.align === 'right' ? 'text-right font-mono-tabular' : 'text-left'
                    } ${col.mono ? 'font-mono-tabular' : ''}`}
                  >
                    {col.render ? col.render(row) : row[col.key]}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
