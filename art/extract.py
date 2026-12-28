import tarfile, json, re
icons="""sunrise footprints compass rocket orbit gamepad-2 mountain snowflake target crown
heart handshake link users heart-pulse star messages-square gift gem swords
sprout leaf flower-2 tree-pine clover rabbit tent map binoculars wind
cloud-rain umbrella zap droplets rainbow fish ship anchor waves sailboat
sun flower cherry apple wheat bug bird trees shovel grape
flame bike route castle flag sword shield shield-check crosshair axe
ice-cream-cone plane ferris-wheel camera shell glasses citrus tree-palm volleyball sun-dim
backpack globe key-round car caravan fuel signpost telescope lamp tent-tree
book-open pencil feather scroll-text library graduation-cap school brain puzzle hourglass
ghost skull cat moon rat candy candy-cane webhook bone eye
coffee soup drumstick cake-slice cookie pizza chef-hat sandwich cup-soda popcorn
bell cloud-snow mountain-snow party-popper calendar-check clock sparkles medal award trophy""".split()
t=tarfile.open('lucide-static.tgz')
available={n.split('/')[-1][:-4] for n in t.getnames() if n.startswith('package/icons/')}
print(len(icons),set(icons)-available)

assert len(set(icons))==120
symbols={k:re.search(r'<svg[^>]*>(.*?)</svg>',t.extractfile(f'package/icons/{k}.svg').read().decode(),re.S)[1].strip() for k in icons}
with open('art/symbols.json','w') as f:json.dump(symbols,f,indent=2)
