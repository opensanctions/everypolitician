# What we may take from a source

This is our working policy, not legal advice.

**Facts are free to use. Text and whole databases are not.** Who held which position, from
when to when, and when they were born are facts. We may take them from any page the public
can read, and we cite the page. That covers nearly all our work, and needs no check.

## When to check

Look at a source's licence and terms only before:

- loading a whole dataset that isn't from an official source,
- writing a job that goes through one non-official site to collect whatever it has,
- publishing text or images from a source, beyond a quoted sentence.

Looking up people we already have, reading an article or citing a page is none of these,
however many people it is for, and whether a person or a script does it.

"Do an IP check" means these three cases. Where the table below says to ask the user, tell
them what the check found.

## What we may take

| Source | Single facts | Many pages, by a job | The whole dataset or list |
| --- | --- | --- | --- |
| **Official**: governments, parliaments, courts, gazettes, ruling parties, international organisations | Yes | Yes | Yes |
| **Open**: Wikidata, public domain, CC0, CC BY, open government licences | Yes | Yes | Yes, with credit where the licence asks for it |
| **Wikipedia** | Yes | Yes | Lists and tables yes, as facts. Never whole articles, or Wikipedia as a whole. |
| **Public**: news, encyclopedias, biographies, universities, NGOs, company sites | Yes | Ask the user | Ask the user |
| **Restricted datasets**: research or commercial databases that are closed, non-commercial or share-alike | Yes, from pages anyone can read | No | No |
| **Other PEP data providers**, and databases that are paid or need a login | No | No | No |

- Official means who publishes, not what the footer says. Lists that state media print for
  the state count too.
- If an official site expressly forbids reusing its data, or sells it, ask the user.
- We license our data commercially, so a non-commercial licence doesn't cover us.
- A site without a licence we can find is public, not restricted. We may use its facts,
  and ask before taking the whole dataset.

## The limits

- **Don't rebuild someone's database.** Going through a restricted dataset record by
  record is copying it, however slowly it is done. So is looking up so many of our people
  there that we end up with much of it.
- **Don't publish their text**, unless its licence allows it. To back up a fact, quote a
  sentence at most, with its URL. `value` and `original_value` are both public. From news,
  `original_value` has only the words that state the value, and a longer quote goes in the
  audit note. Quotes from one page never add up to a large part of it.

## Too much caution is also a mistake

Without a birth date, we may not be able to tell two people of the same name apart.
Leaving out a fact we could have used has a cost, so:

- Don't refuse a source, official or not, because its footer says "all rights reserved" or
  "no use without permission", or because it says nothing. Nearly every site is like that.
- Don't limit a public source to confirming what another one says. It can supply a fact
  alone. Being told that it may serve as a check doesn't mean it may do nothing else.
- Don't put a source's licence on facts taken from it. Facts from Wikipedia don't make our
  file CC BY-SA. Copied text would.
- Don't record licences for single pages.
- Don't park a source as "not checked yet". Check it, or use it for single facts.
- Don't stop at official sites and Wikipedia when they leave a gap. Go on to news and
  biographies.
- Don't turn an instruction about databases into a rule about pages. If one seems to
  forbid ordinary citing, ask the user.

How far to trust a source is a separate question. A source we may use can still be wrong,
so prefer a better one if there is one.

## What to record

- For every value, the URL it came from. This matters more than any licence.
- For a whole dataset we load: publisher, licence, link to the terms, date retrieved.
- If a rights holder objects, stop using the source and tell the user.
