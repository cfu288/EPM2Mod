declare module 'virtual:released-firmware' {
  /** The final releases, oldest first (releasedFirmware.ts). */
  const released: { label: string; level: number }[]
  export default released
}
