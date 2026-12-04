# Changelog

## 0.2.0

First public PyPI release; supersedes the private GitLab-registry 0.1.x builds.

- Incus connectors (`@incus`, `@lxc`), operations (networks, storage pools and volumes, profiles,
  instances, trusted certificates), facts, and the `deploy_incus` server deploy.
- Requires Python 3.11–3.14 and `pyinfra>=3.11,<4`. The 0.1.x line accepted Python 3.10.
- `@ssh/.../@incus/...` chaining is documented but requires the interim pyinfra fork until
  pyinfra-dev/pyinfra#1780 ships; the package itself runs on public pyinfra 3.11.
- Packaging: static version, `py.typed`, metadata in the sdist, Trusted Publishing from GitHub.

## 0.1.1 / 0.1.0

Internal releases published only to the private GitLab package registry; not on PyPI.
