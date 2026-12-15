import { Fragment, useLayoutEffect, useRef } from 'react'
import katex from 'katex'
import 'katex/dist/katex.min.css'

// Prefer display delimiters. Inline dollar math cannot start or end with
// whitespace, and a dollar followed by a digit may start a currency amount.
const delimiters = /\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\]|(?<!\\)\$\$[\s\S]+?(?<!\\)\$\$|(?<![\\$])\$(?![\s$])(?:\\[^\n]|[^$\\\n])+?(?<!\s)\$(?![\d$])/g

function Formula({ source }: { source: string }) {
  const element = useRef<HTMLSpanElement>(null)
  const inlineDollar = source.startsWith('$') && !source.startsWith('$$')
  const size = inlineDollar ? 1 : 2
  const math = source.slice(size, -size)
  const currency = inlineDollar && /^\d/.test(math) && /\s+[a-z]{2,}\b/i.test(math) &&
    !/[\\=+*/<>_^]/.test(math)

  useLayoutEffect(() => {
    if (!element.current) return
    try {
      katex.render(math, element.current, {
        displayMode: source.startsWith('$$') || source.startsWith('\\['),
        trust: false,
        maxSize: 10,
        maxExpand: 500,
      })
    } catch {
      element.current.textContent = source
    }
  }, [math, source])

  return currency ? source : <span ref={element} />
}

export function MathText({ value }: { value: string | null }) {
  if (!value) return null
  const fragments = []
  let position = 0
  for (const match of value.matchAll(delimiters)) {
    const start = match.index
    fragments.push(<Fragment key={`text-${start}`}>{value.slice(position, start)}</Fragment>)
    fragments.push(<Formula key={start} source={match[0]} />)
    position = start + match[0].length
  }
  fragments.push(<Fragment key="tail">{value.slice(position)}</Fragment>)
  return fragments
}
