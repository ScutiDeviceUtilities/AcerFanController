/** `key` prefixes what the app saves in the browser. */
export const APP = { name: 'Acer Fan Controller', key: 'acerfan' }

export const HOME = '/fans'

/** Narrow windows show the first four in the bottom bar, the others on the More page. */
export const NAV = [
  { to: '/fans', label: 'Fans', icon: 'fan' },
  { to: '/presets', label: 'Presets', icon: 'sliders' },
  { to: '/keyboard', label: 'Keyboard', icon: 'keyboard' },
  { to: '/settings', label: 'Settings', icon: 'gear' },
  { to: '/mcp', label: 'MCP', icon: 'blocks' },
  { to: '/hardware', label: 'Hardware', icon: 'pulse' },
]
