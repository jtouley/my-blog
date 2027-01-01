---
layout: post
title: "Everyone Has an Antigua"
date: 2027-02-25
description: "The region on a bag of coffee says little about whose coffee is inside. I went looking for one Guatemalan farm in my catalog of US roasters, and the listing that appears to be it never names it."
categories: data ai engineering
theme: pipelines-and-storage
image: https://jtouley.github.io/my-blog/assets/images/antigua-bag-2013.jpg
---

In 2013 I had a bag of coffee I loved. The label reads Guatemala Antigua San Rafael Urias Estate, with tasting notes of maraschino cherry, white grape and brown sugar, and a date stamp from April of that year. It came from a Chicago roaster that went under, so I can't buy it from them again.

![A one-pound kraft coffee bag on a dark counter, between a hand grinder holding whole beans and an AeroPress. Its pale blue label reads Guatemala Antigua San Rafael Urias Estate, lists maraschino cherry, white grape and brown sugar, carries an April 2013 date stamp, and has line drawings of a volcano and an arched building.](https://jtouley.github.io/my-blog/assets/images/antigua-bag-2013.jpg)

Antigua is a coffee region in Guatemala, and plenty of roasters will sell you a bag with that word on it. Everyone has an Antigua. The region tells you little about what I'm after, which is the producer, the green (unroasted) beans available from that producer this year, and the actual coffee from their farms. Finding that takes much more data than finding a region does.

I realized something similar about wine this summer, in Beaujolais, the Rhône and then Burgundy. An appellation is the named place a wine can legally say it comes from, and in the Rhône I could see two of them at once. From a lookout above the river at Tupin-et-Semons, the Syrah of Côte-Rôtie was one way and the Viognier of Condrieu was the other. Then I drove those roads and tried the wines. Appellations are harder for me to see in California. There's the Russian River Valley and a number of others, but the density of Napa is nothing like what I saw in France.

![The Rhône valley from a lookout at Tupin-et-Semons. Rows of staked vines run down the slope in the foreground, terraced vineyards cover the hillside on the left above a road and a town, and the river bends along wooded hills on the right.](https://jtouley.github.io/my-blog/assets/images/rhone-tupin-et-semons.jpg)

It's just as apparent when I buy white Burgundy. Take two bottles from Domaine Germain, in the village of Saint-Romain. Both are all Chardonnay, picked by hand and aged for about a year in concrete vats and oak barrels. One is labeled only [Saint-Romain](https://www.domaine-germain.com/en/wine-saint-romain/saint-romain-blanc.html). The other is [Saint-Romain Sous le Château](https://www.domaine-germain.com/en/wine-saint-romain/saint-romain-sous-le-chateau-blanc.html), after the vineyard it comes from, and its page adds the altitude and the age of the vines. It gets more new oak and a little longer in steel, but otherwise they're made much the same way, and they taste vastly different. A coffee bag that only says Antigua is like the first bottle, and I'm looking for the second.

## The catalog mostly can't say whose Antigua it is

[registry.coffee](https://registry.coffee/catalog/) is a catalog I built of the coffee that US specialty roasters sell online, read from their own stores once a week. I wanted recommendations drawn from every coffee on sale instead of one shop's list, with no money in the ranking, and I wanted to know where the coffees I love, or ones like them, are right now. There's a lot of information like that about wine, and there isn't as much yet for coffee.

Each week's finished copy of the catalog is called a release. The one for the week of December 28, 2026 has 36,343 coffees in stock from 1,879 roasters. Here is what it knows about who grew the single origins, meaning coffees from one country that aren't blends:

| In stock, December 28, 2026 release | Coffees | With a producer on record |
|---|---|---|
| Guatemala, with Antigua in the name or region | 122 | 16 |
| All single origins with a country | 16,008 | 1,587 |

Those 122 Antiguas come from 101 roasters, and for 106 of them the catalog has nobody to credit. Some of those 16 name only a mill, the place that processes the coffee. A blank means my catalog doesn't have the producer. The store's page might still say.

## Finding one farm means reading every store's own words

I searched the product names, the producer field and the stored product descriptions for the estate's name, and it wasn't there. So I read about the farm on the web, which turned up the family that founded it, the Valdés family. Then I searched the stored descriptions for the family's name, and that brought up a listing from a roaster in Florida that names the founder.

A roaster can describe a farm without ever naming it. That's why I crawl every coffee I can find: the clue may be one sentence on one store's page. My crawler, the program that does the reading, visits each store on my list once a week and tries to be a good guest. It gives its name, RegistryCoffeeBot, and an email address, follows the site's robots.txt (the file that tells bots what they may read) and leaves at least a second between requests.

It also limits how long it will wait, because before I set a limit, a single store asking for a two-hour wait held a crawl for four hours. My rule, written down in [the code's public repository](https://github.com/jtouley/coffee-data-tracker), says of stores that ask for longer that "they can contact us for why, but we'll wait 5 minutes." After five minutes the crawler asks again.

## One listing appears to be my farm, and never says so

The Florida roaster sells the coffee as Guatemala Antigua, and the page doesn't name the farm. The founder it does name is Don Rafael Valdés Quiroa, and farm directory entries for San Rafael Urias name the same man. So this appears to be the farm on my bag. I haven't confirmed it with the roaster, and even if I'm right, it's a different harvest in a different roaster's hands.

Here is how that listing sits in my catalog, with the columns that identify the store left out. NULL and [] both mean empty.

```text
title           Guatemala Antigua
origin_country  Guatemala
origin_region   NULL
producer        NULL
process         NULL
tasting_notes   []
roast_level     medium
in_stock        True
```

It has a country and a roast level. The region, producer, process and tasting notes are all empty, although the page offers more than that. "In stock" means in stock when the crawler read the page on December 28, so it may be gone by the time you read this.

## It isn't all that usable yet

My web searches for the estate also turned up at least two other stores with pages under its name. I only saw them in search results, so I don't know whether they have any to sell. Each way of looking missed something: the web searches never surfaced the Florida listing, and my crawler had never visited those other stores.

To answer my question properly, registry.coffee has to find more of the stores, pull the producer out of the description when the store has written it there, and learn that a founder's name can stand in for a farm's. Until it does, I can't type in a farm and trust what comes back. For the bag in that photo, my best answer as of the December 28 release is a listing in Florida that appears to come from the same farm.
