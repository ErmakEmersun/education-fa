#!/bin/bash

set -e

cd ~ || exit

sudo apt update
sudo apt remove mysql-server mysql-client
sudo apt install libcups2-dev redis-server mariadb-client

# The ephemeral GitHub Actions MariaDB service has no TLS listener.
# Apply the opt-out to all local CLI clients used internally by bench as well.
sudo install -d /etc/mysql/mariadb.conf.d
printf '[client]\nskip-ssl\n' | sudo tee /etc/mysql/mariadb.conf.d/99-ci-no-ssl.cnf >/dev/null

pip install frappe-bench

git clone https://github.com/frappe/frappe --branch "$BRANCH_TO_CLONE" --depth 1
bench init --skip-assets --frappe-path ~/frappe --python "$(which python)" frappe-bench

# This test MariaDB service has no TLS endpoint. Override bench-wide SSL
# settings too, because asset builds without --site read common_site_config.
python - <<'PY'
import json
from pathlib import Path

config_path = Path("~/frappe-bench/sites/common_site_config.json").expanduser()
config = json.loads(config_path.read_text()) if config_path.exists() else {}
config["db_ssl_ca"] = None
config["db_ssl_check_hostname"] = False
config_path.write_text(json.dumps(config, indent=2) + "\n")
PY

mkdir ~/frappe-bench/sites/test_site
cp -r "${GITHUB_WORKSPACE}/.github/helper/site_config.json" ~/frappe-bench/sites/test_site/

mariadb --skip-ssl --host 127.0.0.1 --port 3306 -u root -proot -e "SET GLOBAL character_set_server = 'utf8mb4'"
mariadb --skip-ssl --host 127.0.0.1 --port 3306 -u root -proot -e "SET GLOBAL collation_server = 'utf8mb4_unicode_ci'"

mariadb --skip-ssl --host 127.0.0.1 --port 3306 -u root -proot -e "CREATE USER 'test_frappe'@'localhost' IDENTIFIED BY 'test_frappe'"
mariadb --skip-ssl --host 127.0.0.1 --port 3306 -u root -proot -e "CREATE DATABASE test_frappe"
mariadb --skip-ssl --host 127.0.0.1 --port 3306 -u root -proot -e "GRANT ALL PRIVILEGES ON \`test_frappe\`.* TO 'test_frappe'@'localhost'"

mariadb --skip-ssl --host 127.0.0.1 --port 3306 -u root -proot -e "FLUSH PRIVILEGES"

install_whktml() {
    wget -O /tmp/wkhtmltox.tar.xz https://github.com/frappe/wkhtmltopdf/raw/master/wkhtmltox-0.12.3_linux-generic-amd64.tar.xz
    tar -xf /tmp/wkhtmltox.tar.xz -C /tmp
    sudo mv /tmp/wkhtmltox/bin/wkhtmltopdf /usr/local/bin/wkhtmltopdf
    sudo chmod o+x /usr/local/bin/wkhtmltopdf
}
install_whktml &

cd ~/frappe-bench || exit

# Verify the effective SSL settings used by the local test site without exposing secrets.
./env/bin/python - <<'PY'
import frappe

frappe.init(site="test_site", sites_path="sites")
print("CI effective db_ssl_ca:", repr(frappe.conf.get("db_ssl_ca")))
print("CI effective db_ssl_cert configured:", bool(frappe.conf.get("db_ssl_cert")))
print("CI effective db_ssl_key configured:", bool(frappe.conf.get("db_ssl_key")))
frappe.destroy()
PY


sed -i 's/watch:/# watch:/g' Procfile
sed -i 's/schedule:/# schedule:/g' Procfile
sed -i 's/socketio:/# socketio:/g' Procfile
sed -i 's/redis_socketio:/# redis_socketio:/g' Procfile

bench get-app payments --branch ${BRANCH_TO_CLONE%"-hotfix"}
bench get-app https://github.com/frappe/erpnext --branch "$BRANCH_TO_CLONE" --resolve-deps
bench get-app education "${GITHUB_WORKSPACE}"
bench setup requirements --dev
bench build

bench start &>> ~/frappe-bench/bench_start.log &
CI=Yes bench build --app frappe &
bench --site test_site reinstall --yes

bench --verbose --site test_site install-app payments
bench --verbose --site test_site install-app education