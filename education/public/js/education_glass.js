// Education Desk visual identity: route-aware unit accents only.
// This script never reads or changes user permissions, records, or API data.
;(function () {
  const root = document.documentElement
  const unitPatterns = [
    {
      key: 'executive',
      patterns: [/education[-_/ ]executive/i, /مدیریت اجرایی/],
    },
    { key: 'training', patterns: [/education[-_/ ]training/i, /مدیریت آموزش/] },
    {
      key: 'learners',
      patterns: [/education[-_/ ]learners/i, /مدیریت فراگیران/],
    },
    {
      key: 'faculty',
      patterns: [/education[-_/ ]faculty/i, /مدیریت مربیان/, /مدیریت اساتید/],
    },
  ]

  function currentRouteText() {
    let route = []
    try {
      if (
        typeof frappe !== 'undefined' &&
        typeof frappe.get_route === 'function'
      ) {
        route = frappe.get_route() || []
      }
    } catch (error) {
      // Route parsing is optional; URL and visible workspace title remain fallbacks.
    }
    const heading = document.querySelector(
      '.workspace-title, .page-head .title-text, .page-head h3, .page-title'
    )
    return [
      window.location.pathname || '',
      window.location.hash || '',
      Array.isArray(route) ? route.join(' ') : String(route || ''),
      heading ? heading.textContent : '',
    ]
      .join(' ')
      .toLowerCase()
  }

  function applyEducationTheme() {
    root.setAttribute('data-education-theme', 'crystal')
    const routeText = currentRouteText()
    const match = unitPatterns.find((unit) =>
      unit.patterns.some((pattern) => pattern.test(routeText))
    )
    if (match) {
      root.setAttribute('data-education-unit', match.key)
    } else {
      root.removeAttribute('data-education-unit')
    }
  }

  function start() {
    applyEducationTheme()
    window.addEventListener('popstate', applyEducationTheme)
    window.addEventListener('hashchange', applyEducationTheme)

    if (
      typeof frappe !== 'undefined' &&
      frappe.router &&
      typeof frappe.router.on === 'function'
    ) {
      frappe.router.on('change', applyEducationTheme)
    }

    const observer = new MutationObserver(() => applyEducationTheme())
    if (document.body) {
      observer.observe(document.body, { childList: true, subtree: true })
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start, { once: true })
  } else {
    start()
  }
})()
