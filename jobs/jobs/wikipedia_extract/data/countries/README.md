# Country files

`<code>.yml`, named by rigour territory code, says where Wikipedia covers a country's
office holders and how the country differs from what a reader would expect. This page says
how to write one. [`country.py`](../../country.py) documents every key and refuses unknown
ones.

A file holds what a person has to find out. It never lists positions, their types or
territories: cadre holds those, and missing positions are created there. What is true of
every country belongs in the code or the prompt.

```yaml
languages: [lt, en]     # editions to read; the first is the default `lang` of an entry
since: 1990             # optional, with the reason in a comment
sweep:                  # where to look
  - category: Lietuvos politikai
    depth: 4
  - category: Lietuvos banko vadovai
    depth: 0
    hint: head of the Bank of Lithuania
  - article: Fourteenth Seimas
    lang: en
expect:                 # people the sweep has to find
  Q1525152: Gintaras Goda, president of the Constitutional Court
ignore:
  categories:           # subtrees to leave out everywhere, by language
    en: [Monarchs of Lithuania]
notes: |                # what the models need to know
  Vice-ministers are political appointees in a ministry.
```

## Sweep broadly

A category is only a lead. The articles say who held which office, and people without one
drop out, so a sweep that brings in some strangers is better than one that misses judges.

1. **Office-holders:** `Political office-holders in X`, at depth 4.
2. **Politicians:** `X politicians`, at depth 4. It holds people whose office has no category.
3. **The same in every national language.** Follow the interlanguage links of the English
   categories, or look at how a few members of parliament are filed. The local edition often
   has several times as many people, above all in local government.
4. **Groups that are filed elsewhere.** These are mostly not below the politicians. Look
   for each of them in each language:
   - judges, prosecutors and heads of courts
   - ambassadors and other diplomats
   - the central bank
   - commanders of the armed forces, police and intelligence services
   - senior civil servants, ombudsmen, and heads of agencies, regulators and state companies
   - bishops and other religious leaders
   - party leaders
   - governors, mayors and councillors
   - members of the European Parliament, commissioners and officials of international
     organisations
   - ruling families
5. **List articles** for the current parliament and government, where categories lag behind.
   They also link to other people.

Say in the comment at the top which groups have no category, so that nobody looks twice.

Entries may overlap: a person found by several is read once. Under a broad entry, a narrow
one is only worth keeping if the depth does not reach it, or for its `hint`.

## Prune what is certainly wrong

`people.csv` names the entries that led to each person. To find the subcategory behind a
stranger, look at the categories on their article.

| What is wrong | What to use |
| --- | --- |
| A subtree about another era, a former state, candidates, relatives or fiction | `ignore.categories` |
| A subtree that is wrong under one entry but wanted under another | the entry's `exclude` |
| Offices from before the state or its regime | `since` |
| One person who keeps coming back | `ignore.people`, with the reason |
| A title that is never an office here | `ignore.titles` |
| A mistake in Wikipedia | fix it there |

- Everything below a pruned category goes too, unless it is also filed elsewhere. So check
  what a category called "history" holds before pruning it: it may include the present.
- Leave a mixed category in. A few strangers cost less than the people lost with them.
- If too many people are left, look at `since` and at the depth before dropping a broad
  entry.

People who died, and offices that ended, over 50 years ago are left out by default. Set
`since` only where the present state or regime is younger than that. Someone alive whose
career ended before is still read, and their offices are then marked as too old.

## Expect people

List five to ten people, each standing for a different part of the sweep: a judge, an
ambassador, a general, a bishop, a mayor. A run warns if one is missing or out of scope,
which shows that a category was renamed or a prune went too far. Prefer those who are only
reached by one entry. The head of government is always found and proves little.
Take the QID from the person's own article: a common name often leads to a disambiguation
page.

If someone here has no category, find an entry that leads to them, or choose another and
note the gap in the comment at the top.

## Write notes for the models

`notes` go into the prompts that read the articles and place offices in cadre. Write what
a careful reader from abroad would get wrong:

- the tiers of government, and the local names of their offices and assemblies
- words that mislead, such as a *Bundesrat* that is a chamber in Austria and the government
  in Switzerland
- who is a junior minister and who a civil servant
- how portfolios are renamed, merged and split
- reforms that changed an office, with their year, and states that came before

They are context, never evidence, so don't name office holders. Any change to them asks
about everyone again, so finish them before the first full run.

## Procedure

1. Write the file, then list the people. This asks no model:
   `python -m jobs.wikipedia_extract <code> --output <dir>`. A large country has thousands
   of categories, and the first listing can take an hour.
2. Read the log for categories that are empty or missing, excluded ones that are not below
   their entry, and expected people who were not found.
3. In `seeds.csv`, look for entries with few people or none that only they lead to.
   In `people.csv`, read a random few dozen rows for strangers and other eras. Prune, repeat.
4. Note how many people are in scope. Each costs a request to the model.
5. Run with `--limit 20` and read the results against the articles. Improve the `notes`.
6. Only then run it in full.
