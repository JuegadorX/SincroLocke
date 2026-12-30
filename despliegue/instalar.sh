#!/usr/bin/env bash
# Instala o actualiza Sincrolocke como servicio de systemd.
#   sudo ./despliegue/instalar.sh nombre.tu-red.ts.net [puerto]
set -euo pipefail

host="${1:-}"
puerto="${2:-8765}"
if [[ $EUID -ne 0 || ! "$host" =~ ^[a-z0-9-]+(\.[a-z0-9-]+)+$ || ! "$puerto" =~ ^[1-9][0-9]{3,4}$ ]]; then
    echo "Uso: sudo $0 nombre.tu-red.ts.net [puerto]   (el nombre que te da Tailscale, sin https:// ni puerto)" >&2
    exit 1
fi
aqui="$(cd "$(dirname "$0")/.." && pwd)"
destino=/opt/sincrolocke

python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Hace falta Python 3.10 o más nuevo." >&2; exit 1; }
python3 -c 'import ensurepip' 2>/dev/null || { echo "Falta el módulo venv: sudo apt install python3-venv" >&2; exit 1; }

# Si el puerto lo usa otro programa, no se toca nada
if [[ -n "$(ss -ltnH "sport = :$puerto")" ]] && ! { systemctl is-active --quiet sincrolocke && grep -qx "SINCROLOCKE_PUERTO=$puerto" /etc/sincrolocke.conf; }; then
    echo "El puerto $puerto ya lo usa otro programa. Elige otro: sudo $0 $host 8767" >&2
    exit 1
fi

id sincrolocke >/dev/null 2>&1 || useradd --system --home-dir /nonexistent --no-create-home --shell /usr/sbin/nologin sincrolocke

# El código es de root: el servicio puede leerlo, pero no cambiarlo
umask 022
install -d -m 755 "$destino"
rm -rf "$destino/servidor.nuevo"
cp -r --no-preserve=all "$aqui/servidor" "$destino/servidor.nuevo"
[[ -x "$destino/venv/bin/python" ]] || python3 -m venv "$destino/venv"
"$destino/venv/bin/python" -m pip install --quiet --disable-pip-version-check --require-hashes --only-binary :all: -r "$aqui/requisitos.txt"
rm -rf "$destino/servidor"
mv "$destino/servidor.nuevo" "$destino/servidor"
if [[ -f "$aqui/lanzador/Sincrolocke.exe" ]]; then      # opcional: el exe que se descarga desde la web
    install -D -m 644 "$aqui/lanzador/Sincrolocke.exe" "$destino/lanzador/Sincrolocke.exe"
fi

printf 'SINCROLOCKE_HOSTS=%s\nSINCROLOCKE_PUERTO=%s\n' "$host" "$puerto" > /etc/sincrolocke.conf
install -m 644 "$aqui/despliegue/sincrolocke.service" /etc/systemd/system/sincrolocke.service
cat > /usr/local/bin/sincrolocke-gestion <<'G'
#!/bin/sh
# sudo sincrolocke-gestion crear-admin NOMBRE | clave NOMBRE | borrar NOMBRE | borrar-lockes NÚMERO... | cambiar-roms NÚMERO < cambio.roms | aprende < aprende.json
cd /opt/sincrolocke && exec runuser -u sincrolocke -- env SINCROLOCKE_DATOS=/var/lib/sincrolocke PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m servidor.gestion "$@"
G
chmod 755 /usr/local/bin/sincrolocke-gestion

systemctl daemon-reload
systemctl enable --quiet sincrolocke
systemctl restart sincrolocke
for _ in $(seq 20); do
    if curl -fsS -H "Host: $host" "http://127.0.0.1:$puerto/" 2>/dev/null | grep -q Sincrolocke; then
        echo "Listo. Si es la primera vez, crea tu cuenta:  sudo sincrolocke-gestion crear-admin TU_NOMBRE"
        exit 0
    fi
    sleep 1
done
echo "El servicio no responde. Mira: journalctl -u sincrolocke -n 50" >&2
exit 1
