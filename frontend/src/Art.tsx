export function Art() {
  return (
    <svg
      viewBox="0 0 530 400"
      aria-hidden="true"
      className="art"
      fill="none"
      stroke="#172955"
      strokeWidth="2.6"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <defs>
        <pattern id="grid" width="18" height="18" patternUnits="userSpaceOnUse">
          <path d="M18 0H0V18" stroke="#d5e2ff" strokeWidth="1.3" />
        </pattern>
      </defs>
      <g transform="rotate(12 300 200)">
        <rect x="160" y="63" width="268" height="289" rx="14" fill="#152958" />
        <rect x="153" y="56" width="268" height="289" rx="14" fill="#5878ff" />
        <path d="M421 93h22q8 0 8 9v38q0 8-8 8h-22" fill="#ffac98" />
        <path d="M421 160h22q8 0 8 9v38q0 8-8 8h-22" fill="#8be0bc" />
      </g>
      <g transform="rotate(-9 230 200)">
        <rect x="102" y="45" width="263" height="293" rx="12" fill="#afc4ff" />
        <rect x="96" y="39" width="263" height="292" rx="12" fill="white" />
        <rect
          x="96"
          y="39"
          width="263"
          height="292"
          rx="12"
          fill="url(#grid)"
        />
        <path d="M126 40V330" stroke="#ffaea1" strokeWidth="1.6" />
        {Array.from({ length: 10 }, (_, i) => (
          <g key={i} transform={'translate(105 ' + (59 + i * 28) + ')'}>
            <circle r="4" fill="#24345d" />
            <rect x="-22" y="-3" width="22" height="6" rx="3" fill="#fff" />
          </g>
        ))}
        <path stroke="#ffe27a" strokeWidth="22" d="M151 79h122" />
        <text
          x="146"
          y="87"
          stroke="none"
          fill="#172955"
          fontFamily="Georgia"
          fontWeight="bold"
          fontSize="22"
          fontStyle="italic"
        >
          f(x) = x² + 2
        </text>
        <path d="M147 211h173l-6 -5m6 5-6 5M190 233V115l-6 7m6-7 6 7" />
        <path d="M155 132Q215 321 304 118" stroke="#375bfa" strokeWidth="4" />
        <path d="M154 199L302 136" strokeDasharray="5 6" />
        <circle cx="172" cy="191" r="5" fill="#ff907d" />
        <circle cx="291" cy="141" r="5" fill="#ff907d" />
        <path
          d="M147 259h84m-84 18h130m-130 18h64"
          stroke="#94a8dd"
          strokeWidth="5"
        />
      </g>
      <g transform="translate(292 236) rotate(7)">
        <rect x="4" y="6" width="156" height="112" rx="10" fill="#182959" />
        <rect width="156" height="112" rx="10" fill="#fffefa" />
        {[23, 54, 85].map((y, i) => (
          <g transform={'translate(18 ' + y + ')'} key={i}>
            <circle r="9" cx="6" fill="#90e6be" strokeWidth="1.8" />
            <path d="M2 0l3 3 5-6" strokeWidth="2" />
            <path
              d={'M30 0h' + (i === 2 ? 52 : 81 - i * 14)}
              strokeWidth="6"
              stroke="#4965db"
            />
          </g>
        ))}
      </g>
      <g transform="translate(444 84) rotate(32)">
        <rect width="23" height="165" rx="5" fill="#ffcf49" />
        <path d="M0 157l11 32 12-32z" fill="#ffead4" />
        <path d="M8 179l3 10 4-10z" fill="#12264e" />
        <path d="M0 21h23V6Q23 0 17 0H6Q0 0 0 6z" fill="#ff9484" />
        <path d="M0 22h23v9H0z" fill="white" />
        <path d="M8 32v122" />
      </g>
      <path
        d="M49 62q-1 25-23 28 22 1 23 27 3-25 24-27-21-3-24-28ZM472 225q0 16-15 18 15 1 15 17 3-16 16-17-14-2-16-18Z"
        fill="#ffcf49"
      />
      <path
        d="M23 264q-18 44 39 37t-3-29q-32 9 45 71m-4-21 5 22-23-3"
        strokeDasharray="6 6"
      />
      <path
        d="M380 39l12-20m3 31 22-10m-51-7-1-14"
        stroke="#375bfa"
        strokeWidth="4"
      />
    </svg>
  )
}
