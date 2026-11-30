fx_version 'cerulean'
games { 'gta5' }

description 'Daily and weekly login rewards'

dependencies { 'es_extended', 'oxmysql' }

shared_scripts { '@es_extended/imports.lua', 'config.lua' }
server_scripts { '@oxmysql/lib/MySQL.lua', 'server/main.lua' }
client_scripts { 'client/main.lua' }
