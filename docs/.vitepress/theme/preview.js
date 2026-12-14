import previews from '../previews.json'

// A blurred miniature to lie behind a picture or film of docs/media, so that nothing is ever an empty box.
export function preview(name, ...above) {
  if (!previews[name]) throw new Error(`No preview of ${name}: run docs/.vitepress/previews.py`)
  return { background: [...above, previews[name]].map(url => `url(${url}) center / cover`).join(', ') }
}
