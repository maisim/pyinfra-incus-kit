from pyinfra_incus_kit import operations

# Run this on the Incus Host (e.g. fakeincustests)

operations.instance(
    name="Create MyPhpMariaDBApp container (Debian Trixie)",
    instance="myphpmariadbapp",
    image="images:debian/trixie",  # Debian 13
    running=True,
)
