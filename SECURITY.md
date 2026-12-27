# Security policy

## Authorized use

Use the scraper and checker only for network measurement and security work you are
authorized to perform. Public proxies are untrusted infrastructure and may observe or
alter traffic. Do not route credentials, private data, or third-party traffic through a
relay merely because it passed the checker.

## Reporting

Report suspected vulnerabilities privately to the maintainer. Include the affected commit,
runtime and dependency versions, a minimal reproduction, relevant sanitized output, and
the impact. Avoid broad scans when reproducing a problem.

Do not attach live proxy lists, private traffic, credentials, API keys, cookies, or personal
data. Rotate any secret exposed during testing.

## Generated data

The scraper writes captured and alive lists under `result/`; the quick-check helper can
write an additional live-proxy list. Treat these files as untrusted, potentially sensitive
runtime data and keep them outside commits and issue reports.
