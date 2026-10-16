export function resolveAppFileUrl(url: string | null | undefined): string | null {
  if (!url) {
    return null
  }

  if (typeof window === 'undefined') {
    return url
  }

  try {
    const parsed = new URL(url, window.location.origin)
    if (!parsed.pathname.startsWith('/files/')) {
      return url
    }

    return `${window.location.origin}${parsed.pathname}${parsed.search}${parsed.hash}`
  } catch {
    if (url.startsWith('/files/')) {
      return `${window.location.origin}${url}`
    }

    return url
  }
}