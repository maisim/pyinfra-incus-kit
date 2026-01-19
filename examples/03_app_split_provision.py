from pyinfra_incus import operations

# Run this on the Incus Host (e.g. fakeincustests)

operations.instance(
    name="Create MyPhpMariaDBApp container (Debian Trixie)",
    instance="myphpmariadbapp",
    image="images:debian/trixie",  # Trixie is Debian 13 (testing)
    running=True,
)
