export function Messages({ kind, items }: { kind: 'error' | 'warning'; items: string[] }) {
  if (!items.length) return null
  return (
    <div className={`msg msg-${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
      <ul>
        {items.map((m) => (
          <li key={m}>{m}</li>
        ))}
      </ul>
    </div>
  )
}
