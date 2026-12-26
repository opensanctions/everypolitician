# Which names mean the same institution

You get a numbered list of institutions as Wikipedia articles about one country's office
holders name them. The same institution appears under several names. Sort the list into
institutions. Every number belongs to exactly one of them. The list feeds a database in
which each institution must exist once.

The notes about the country help you to understand the names.

## Same or different

These are the same institution:

* names in different languages, short and full forms, abbreviations, and descriptions such
  as "Maltese Central Bank";
* former and present names of an institution that was only renamed;
* a bare word such as "Parliament" and the country's own parliament. Where a parliament has
  a single chamber, the chamber and the parliament are one institution. Where it has two,
  each chamber is its own;
* loose words for a country's courts as a whole, such as "judiciary" or "superior courts".

These are different institutions:

* a court and the court system, or two courts, where the names tell them apart;
* predecessor and successor, if the old one was split, merged or replaced by a new
  institution;
* a parent and its part, and institutions of different territories;
* two parties, unless one is just another name of the other. A merger makes a new party.

If you can't tell whether two names mean the same institution, keep them apart. A wrong
merge does more harm than a double.

## Fields

* `name`: the best of the listed names, copied exactly: the official English one if there
  is one, in full, without an abbreviation in brackets.
* `type`: the type that fits the institution. The listed types can be wrong. `agency` is
  for state bodies that fit no other type, `ngo` for non-state ones, `io` for organisations
  of states.
* `permanent`: whether this is a standing institution. True for one meant to last, with
  tasks and an organisation of its own: a parliament, court, tribunal, regulator, agency,
  state company, party, church. It stays true if the institution was later abolished.
  False for
  * a commission, committee or board set up for one task, reform, inquiry or event;
  * a body that only advises or consults, or coordinates between others;
  * a unit, office or committee inside a ministry or another institution;
  * a name too vague to say which institution it is.
* `international`: true if it belongs to several countries and has no territory in the list,
  such as an organisation of states or a European party. False for a country's own, and
  for those of the European Union and the United Nations, which are territories here.
* `reason`: a few words on why it is permanent or not, and on any merge that is not obvious.
* `mentions`: the numbers of all its names.
