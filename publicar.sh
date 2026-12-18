#!/bin/sh
# Copia el catálogo y el panel al servidor web (nginx sirve /var/www/tribu en guajiranetwork.ve/tribu/)
set -e
cd "$(dirname "$0")"
sudo mkdir -p /var/www/tribu/panel /var/www/tribu/inv
sudo cp index.html inventario.js logo.webp logo.png icon-192.png /var/www/tribu/
sudo cp -r img img2 /var/www/tribu/
sudo cp panel/index.html /var/www/tribu/panel/
sudo rsync -a inv/ /var/www/tribu/inv/ && sudo chown -R ubuntu:ubuntu /var/www/tribu/inv
sudo systemctl restart tribu-api
echo "publicado: https://guajiranetwork.ve/tribu/"
