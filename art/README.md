# The Hunter’s Journal artwork

The [annual template](../web/overview.png) and [stag avatar](../web/avatar.png) are built-in ImageGen adaptations of the supplied Haven references. The ten grayscale texture atlases contain twelve illustrated scenes each. The first scene of each month doubles as its overview medal.

The browser renderer in badges.js combines the scene, segmented compass ring, a small [Lucide](https://lucide.dev/license) symbol for the task and a bronze, silver or gold finish. See [licence](../web/LUCIDE-LICENSE.txt). Each of the 360 outputs in web/badges is a transparent 400 × 400 PNG numbered 001 to 120 in calendar order. Database IDs remain independent.

The art tools are optional. To rebuild from the included atlases and symbols.json install Python Playwright and Chromium and run `python art/render.py` from the project root, or `python art/render.py msedge` on a Windows host with Edge. The included extract.py recreates symbols.json if given lucide-static 0.525.0 as lucide-static.tgz. The renderer does not need this archive.

## Pairing artwork and hunts

[assignments.csv](assignments.csv) maps each calendar slot to a numbered source scene and a small symbol. The scene numbers count across the original sheets, with scene 1 in the first cell of atlas.png, scene 2 in the first cell of atlas2.png and scene 11 in the second cell of atlas.png. The draft hunt name is a reference for the person choosing artwork. The bot always reads live titles from the signed bank.

Keep each scene and symbol unique. After changing the assignments, run art/render.py followed by art/prepare.py, preview.py and deploy/package.py. Review the new draft in preview/chapters.html. Only the finished images go into the public site archive.

## Built-in ImageGen prompts

### Annual background

Edit this specific landscape reference as a reusable dynamic Discord journal background. Preserve exact 3:2 landscape composition, the large gold "A HUNTER’S HAVEN" brush-lettering logo, mountains, crossed arrows, intricate metallic borders, textures, dark pine silhouettes, palette, 4 columns and 3 rows of 12 perfectly aligned panels and the bottom compass. Replace the words "STAMP CARD" with exactly "THE HUNTER’S JOURNAL" in the same gold serif capitals. Erase the year 2027 only, leaving the blank horizontal space for dynamic year text. Keep all 12 month headings in place, exact spelling JANUARY FEBRUARY MARCH APRIL / MAY JUNE JULY AUGUST / SEPTEMBER OCTOBER NOVEMBER DECEMBER. Keep the thin ornamental dividers. Erase all twelve circular placeholder emblems and the small mountain symbols inside so the area beneath each month's divider is just the original empty nearly-black textured background with pine trees in the corners for later programmatic badge placement. No added text, no badges.

### Avatar

Create a single square Discord avatar, matching the provided ornate raised gold hunting and compass badges. One striking, tightly framed front-facing majestic living stag head with magnificent antlers, sculpted bas-relief, in burnished warm gold on blackened steel, bright beveled rim lighting, dark brass shadows. Behind the stag faint mountains and pine trees. A thick weathered gold round compass ring with four sharp faceted compass needles at the cardinals. Centered and perfectly circular, fills 92% of square safe for a round crop. Textured black background. Make the living stag and strong antler silhouette instantly readable small. No skull, no book, no lettering, no text, no plate, no numerals, only ONE gold badge.

### Scene atlas 1

Design one single polished, production-ready game texture atlas to wrap around 12 monthly medallions, landscape EXACTLY 4:3. It is a seamless contact sheet with precisely 4 equal columns by 3 equal rows of SQUARE scenes. Each cell fills its tile from edge to edge, no gutters, no borders, no graphic frame or compass, NO circles around them, NO lettering, no text. Use the extreme detail and tactile high contrast embossed metal bas-relief artwork INSIDE the SILVER medallions of these references. Render only the interior square artwork. Monochrome black and silver grayscale, strong white sparkling bevel edges against rough black oxidized steel and etched shadows. Every scene is composed for circular cropping with the main bold silhouette centered and large, scenic mountains, pine trees, glowing etched moon and cliff details behind it. 12 different iconic wilderness scenes. First row: lone howling wolf, towering mountain ridge with a winding river, front-facing antlered stag skull, giant bear paw print. Second row: soaring eagle, a log cabin at night, roaring grizzly bear, woodland fox. Third row: a great horned owl, pair of crossed arrows, magnificent living stag, giant lone snowy pine with northern lights. Identical scale and lighting, all monochrome silver, absolutely no colors. 4 columns and 3 rows in a perfect grid, fully bleed the art into the neighbouring square. NO outer margins. Final output is a single landscape video-game texture atlas.

### Scene atlases 2–10

The first atlas was the style reference. Each used this prompt with a different subject list.

Design one single polished, production-ready game texture atlas to wrap around 12 monthly medallions, landscape EXACTLY 4:3. It is a seamless contact sheet with precisely 4 equal columns by 3 equal rows of SQUARE scenes. Each cell fills its tile from edge to edge, no gutters, no borders, no graphic frame or compass, NO circles around them, NO lettering, no text. Use the extreme detail and tactile high contrast embossed metal bas-relief artwork INSIDE the SILVER medallions of these references. Render only the interior square artwork. Monochrome black and silver grayscale, strong white sparkling bevel edges against rough black oxidized steel and etched shadows. Every scene is composed for circular cropping with the main bold silhouette centered and large, scenic mountains, pine trees, glowing etched moon and cliff details behind it. 12 different iconic wilderness scenes. Replace every subject in the example atlas with these NEW distinct subjects. First row: [subjects]. EXACTLY four columns, three rows. Use the example as layout and style only. Each scene edge to edge square. No frames. No letters.

2. howling arctic wolf in a blizzard, rearing wild horse, elks drinking at a lake, cougar leaping. Row two: prowling lynx, airborne trout, bighorn sheep, buffalo. Row three: raven perched on a branch, coiled viper, running hare, reindeer with a bell

3. icebound castle, flaming heart in thorns, windmill on hill, stormy lighthouse. Row two: timber footbridge, lone watchtower, stone sea arch, distant pyramid. Row three: arching ancient library, gothic manor, mill with water wheel, cathedral glowing in snow

4. snowy mountaineering ice axe, two hands clasping in friendship, budding oak sapling, lightning bolt striking a lake. Row two: large wild rose, crossed broadswords, palm tree on a small island, camper van. Row three: ancient open book, mysterious hooded ghost, blazing campfire, wrapped present beneath pine

5. shooting star over icy mountain, shield with a heart, curled fern, great cresting wave. Row two: blossoming cherry tree, burning torch, sun over sailing boat, old iron key. Row three: feather quill in a pot, solitary bat, harvest wheat, two clinking goblets

6. lone climber with a flag at peak, two swans, hare leaping under moonlight, a large anchor and rope. Row two: winged bee above flower, knight's helmet, leaping dolphin, pack on a tree stump. Row three: hourglass, haunted jack-o-lantern, ornate coffee mug, ornate sleigh on a snowy mountain

7. antique compass rose, flying dove holding olive branch, ancient stone archway, ship in a storm. Row two: soaring falcon, shield with stag, rolling sand dunes and sun, classic off-road jeep. Row three: rolled parchment map, skull and candles, steaming cauldron, shooting stars over a village

8. great snowflake, paired wolves, running stallion, waterfall into lake. Row two: ladybug on a leaf, archery target with arrow, Ferris wheel, traveller with lantern. Row three: graduation cap, black cat and full moon, apple on tree, two crossed skis

9. stone crown on a rock, faceted gem, four leaf clover, speeding hare. Row two: pinecone, crossed axes, an ice cream cone, vintage motorbike. Row three: jigsaw pieces, spider on web, owl in flight, antique alarm clock

10. footprint in snow, two crossed keys, old tent among pines, large whale tail above the sea. Row two: spreading oak, crossed spears, vintage camera, antique telescope on tripod. Row three: dragon curled on tower, raven skull, basket of mushrooms, ornate winner's trophy

## Alternate early cover (unused)

Create a very wide panoramic full-bleed landscape illustration, a premium vintage national park screenprint with subtle paper grain. Late golden evening in the wilderness. On the RIGHT third a magnificent silhouetted stag with a full crown of antlers stands on a forested rocky outcrop facing a pale yellow round sun above layered jagged mountains, a winding light river and a tiny distant watchtower. Many rich layers of silhouetted evergreen trees, muted jade mist, deep blue spruce shadows, golden ochre sky, small birds. Screenprinted decorative fine engraved details, iconic elegant shapes, strong atmospheric depth, limited colors. Left third is dark quiet deep-green trees in shadow to allow for future text, transitions smoothly to the view on the right. Edge to edge flat artwork, no typography, no letters, no border, no poster mockup, no UI. Extremely wide landscape 3:1 aspect ratio.

## Parchment chapters

The chapter frame in art/parchment.png was generated with the built-in ImageGen tool. The renderers use [Cinzel](https://github.com/google/fonts/tree/main/ofl/cinzel) and [EB Garamond](https://github.com/google/fonts/tree/main/ofl/ebgaramond). Their SIL Open Font Licences are included in web/fonts.

The Pi uses pre-sized layers from the repository. After changing the artwork or placement, run `python art/prepare.py` on a workstation with Playwright and Chromium, or `python art/prepare.py msedge` on Windows with Edge. The offline browser draws the annual and monthly tile sheets in layers/ and the parchment background in web/. The tile positions in art/prepare.html match cards.py. Run `python preview.py` to refresh the sample pages, then `python deploy/package.py` to rebuild the archives.

### Parchment prompt

Create a flat, full bleed 3:2 landscape game UI background texture for a handsome antique hunter's field journal page. Viewed straight down, square corners aligned exactly to image edges with NO perspective, NO book mockup, no tabletop. One single wide blank sheet of pale warm ivory parchment, faint natural fibers and subtle speckling, luminous even light honey center scoring high contrast with dark brown ink to be added later. Deep amber antiqued distressed edges, a slim darker burnished leather margin on the extreme left with tiny sewn dark cord stitch binding loops. Ornamental thin double-line sepia and faded gold ink frame inset 2% around the parchment with intricate Art Nouveau vintage engraved woodland corner ornaments. ONLY the corners contain fine pen and ink landscape details: a small group of firs on rocky mountains bottom left and right, leafy branches and pinecones in top corners, a tiny elegant compass rose centered on the bottom border. These ornaments are restrained and pale around the outermost 7 percent so the main page is clear. Generous EMPTY uninterrupted parchment, the entire central 86% must be blank pale warm parchment with only subtle texture and atmospheric wear. Premium, authentic aged 19th-century illustrated field guide. No words, no letters, no digits, no stamps, no symbols in center, no panel lines or grids, no wrinkles or tears in the center.
