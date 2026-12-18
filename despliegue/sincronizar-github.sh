#!/bin/sh
# Sube a GitHub los cambios hechos desde el panel (productos.json y fotos nuevas). Corre cada noche por cron.
cd /home/ubuntu/proyectos/tribu-urbana || exit 1
rsync -a --delete /var/www/tribu/inv/ inv/
git add datos/productos.json inv
git diff --cached --quiet && exit 0
git -c user.name="guajiranetwork" -c user.email="guajiranetwork@users.noreply.github.com" commit -q -m "Panel: cambios de productos $(date +%F)"
git push -q origin main
