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

Antigua is a coffee region in Guatemala, and plenty of roasters will sell you a bag with that word on it. Everyone has an Antigua. The region tells you little about what I'm after, which is the producer, the green (unroasted) beans a roaster can get this year, and the actual coffee from those farms. Finding that takes much more data than finding a region does.

## The catalog mostly can't say whose Antigua it is

[registry.coffee](https://registry.coffee/catalog/) is a catalog I built of the coffee that US specialty roasters sell online, read from their own stores once a week. I wanted recommendations drawn from every coffee on sale instead of one shop's list, with no money in the ranking, and I wanted to know where the coffees I love, or ones like them, are right now. There's a lot of information like that about wine, and there isn't as much yet for coffee.

The release for the week of December 28, 2026 has 36,343 coffees in stock from 1,879 roasters. Here is what it knows about who grew the single origins, meaning coffees from one country that aren't blends:

| In stock, December 28, 2026 release | Coffees | With a producer on record |
|---|---|---|
| Guatemala, with Antigua in the name or region | 122 | 16 |
| All single origins with a country | 16,008 | 1,587 |

Those 122 Antiguas come from 101 roasters, and for 106 of them the catalog has nobody to credit. Even some of the 16 name a mill, where coffee is processed, and leave the farm out. A blank means my catalog doesn't have the producer. The store's page might still say.

## Finding one farm means reading every store's own words

I searched the product names, the producer field and the stored product descriptions for the estate's name, and it wasn't there. A roaster can describe a farm without ever naming it, though, and every roaster writes its descriptions differently. That is why crawling every coffee matters so much to me: the clue may be one sentence on one store's page.

So my crawler, the program that does the reading, goes to each store on my list every week, and it tries to be a good guest. It introduces itself as RegistryCoffeeBot with a web page and an email address. It follows each site's robots.txt, the file where a site tells bots what they may read. It leaves at least a second between requests to the same store. It also caps how long it will wait for a store that asks it to slow down. My rule for that, written down in [the code's public repository](https://github.com/jtouley/coffee-data-tracker), is that "they can contact us for why, but we'll wait 5 minutes." If a store's server asks it to back off for an hour, it waits five minutes and asks again.

## One listing appears to be my farm, and never says so

A roaster in Florida sells a coffee called Guatemala Antigua. The page doesn't name the farm, but it does name the founder, Don Rafael Valdés Quiroa. I searched the web, and farm directory entries for San Rafael Urias name the same founder. So this appears to be the farm on my bag. I haven't confirmed it with the roaster, and even if I'm right, it's a different harvest in a different roaster's hands.

Here is how that listing sits in my catalog, with the columns that identify the store left out:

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

It has a country and a roast level. The region, producer, process and tasting notes are all empty, although the page offers more than that. What ties this listing to my bag is a founder's name, in a paragraph my catalog stores and doesn't yet understand. "In stock" means in stock when the crawler read the page on December 28, so it may be gone by the time you read this.

## It isn't all that usable yet

My web searches for the estate also turned up at least two other stores with pages under its name. I only saw them in search results, so I don't know whether they have any to sell. Each way of looking missed something: searching for the name never surfaced the Florida listing, and my crawler had never visited those stores.

To answer my question properly, registry.coffee has to find more of the stores, pull the producer out of the description when the store has written it there, and learn that a founder's name can stand in for a farm's. Until it does, I can't type in a farm and trust what comes back. For the bag in that photo, my best answer as of the December 28 release is a listing in Florida that appears to come from the same farm.
