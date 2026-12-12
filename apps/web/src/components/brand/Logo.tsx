/** Logo SEMWEB: logo lengkap (gambar) dan simbol model jalur (SVG) untuk latar gelap. */

export function Logo({ height = 36 }: { height?: number }) {
  return <img className="logo" src="/logo.png" alt="SEMWEB · Web-Based SEM-PLS Analysis" height={height} />
}

/** Simbol model jalur dari logo. `light` = garis putih untuk latar navy. */
export function LogoMark({ size = 48, light = false }: { size?: number; light?: boolean }) {
  const stroke = light ? '#ffffff' : 'var(--navy-900)'
  const fill = light ? 'transparent' : '#ffffff'
  return (
    <svg
      className="logo-mark"
      viewBox="70 130 560 440"
      width={(size * 560) / 440}
      height={size}
      fill="none"
      stroke={stroke}
      strokeWidth={13}
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <g fill={fill}>
        {[160, 222, 286, 372, 436, 500].map((y) => (
          <rect key={y} x={97} y={y} width={46} height={38} />
        ))}
      </g>
      <path d="M143 179 L196 200 M143 241 H190 M143 305 L196 284 M143 391 L196 412 M143 455 H190 M143 519 L196 498" />
      <path d="M330 265 L428 302 M330 429 L429 385" />
      <path d="M457 314 L420 314 L432 287 Z M458 373 L434 400 L421 373 Z" fill={stroke} strokeWidth={4} />
      <g fill={fill}>
        <circle cx={258} cy={242} r={69} />
        <circle cx={258} cy={452} r={69} />
      </g>
      <circle cx={528} cy={342} r={70} fill={light ? 'var(--teal-400)' : fill} stroke={light ? 'var(--teal-400)' : stroke} />
    </svg>
  )
}
