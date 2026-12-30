"""The websites each language's packages come from."""

PACKAGE_SITES = {
    "python": ("pypi.org", "files.pythonhosted.org"),
    "typescript-react": ("registry.npmjs.org",),
    # Any JavaScript or TypeScript project, whatever rules it loads.
    "node": ("registry.npmjs.org",),
}


def missing_sites(stack: tuple[str, ...], listed: tuple[str, ...]) -> tuple[str, ...]:
    """The package sites of these languages that are not on the list yet, each once."""
    sites = (site for language in stack for site in PACKAGE_SITES.get(language, ()))
    return tuple(site for site in dict.fromkeys(sites) if site not in listed)
