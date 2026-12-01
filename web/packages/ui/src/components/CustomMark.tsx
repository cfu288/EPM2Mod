/** The label after the name of a film simulation the reader made from a LUT. */
export function CustomMark({ inverted = false }: { inverted?: boolean }) {
  return (
    <span
      className={`ml-2 inline-block border px-1 align-[1px] text-[10px] leading-4 font-bold tracking-wide uppercase ${inverted ? 'border-white' : 'border-ink'}`}
    >
      Custom
    </span>
  )
}
