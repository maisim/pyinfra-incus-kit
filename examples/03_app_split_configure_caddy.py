from pyinfra.operations import apt, files, mysql, server, systemd

# Run this on the Container (e.g. @incus/myphpmariadbapp)

# 1. Install Dependencies
apt.packages(
    name="Install Caddy, MariaDB, PHP",
    packages=[
        "caddy",
        "mariadb-server",
        "php-fpm",
        "php-mysql",  # Drivers
        "php-xml",
        "php-mbstring",
        "php-curl",
        "php-gd",
        "php-intl",
        "php-zip",
        "curl",  # Useful
    ],
    update=True,
)

# 2. Database Setup
# Note: In a real scenario, secure the root password. Here we assume generic dev setup.
mysql.database(
    name="Create myphpmariadbapp database",
    database="myphpmariadbapp",
)

mysql.user(
    name="Create myphpmariadbapp user",
    user="myphpmariadbapp",
    password="myphpmariadbapp_password",  # CHANGE THIS
    privileges=["myphpmariadbapp.*"],
)

# 3. Web Server (Caddy) Setup
# We configure Caddy to serve /var/www/html with PHP support
# myphpmariadbapp usually lives in /var/www/html/myphpmariadbapp/htdocs

# Ensure generic PHP-FPM socket symlink (Trixie ships php8.4-fpm.sock, not the generic name)
server.shell(
    name="Ensure generic PHP-FPM socket symlink",
    commands="ln -sf /run/php/php*-fpm.sock /run/php/php-fpm.sock",
)

# Ensure web root exists
files.directory(
    name="Ensure web root exists",
    path="/var/www/html/myphpmariadbapp",
    user="www-data",
    group="www-data",
    mode="755",
    recursive=True,
)

# Basic Caddyfile
caddyfile = """
:80 {
    root * /var/www/html/myphpmariadbapp/htdocs
    php_fastcgi unix//run/php/php-fpm.sock
    file_server
}
"""

files.put(
    name="Configure Caddy",
    src=caddyfile,
    dest="/etc/caddy/Caddyfile",
    user="root",
    group="root",
    mode="644",
)

# Reload Caddy
systemd.service(
    name="Reload Caddy",
    service="caddy",
    running=True,
    reloaded=True,
)
