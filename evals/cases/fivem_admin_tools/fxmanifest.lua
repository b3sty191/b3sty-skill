fx_version 'cerulean'
games { 'gta5' }

description 'Staff money tools, compensation and redeemable credits'

dependencies { 'es_extended' }

shared_scripts { '@es_extended/imports.lua', 'config.lua' }
server_scripts { 'server/main.lua' }
client_scripts { 'client/main.lua' }
