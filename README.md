# gedcom2wiki
Convert GEDCOM to a Wiki style family tree along with some data validation on the tree. This program will go through a GEDCOM file and generate a static website that reads like a family history book:

- A page for each person, with an opening paragraph, a timeline of their life, and their family
- Pages for each family, surname, place and source
- A map with pins for the places where people were born, married, died and were buried
- A page that tells how any two people are related
- An interactive tree and a search box
- A data validation report. Likely mistakes, such as someone born in 1819 who is still alive, are also marked on the page of the person

Most examples I've seen online either require you to post information to a public website or are old outdated programs, so I decided to make my own.
I built this because 1) sharing family trees from standard websites like Ancestry.com or MyHeritage.com sucks and 2) they are great to edit and research family trees, but suck for just viewing people/families. Being able to easily just search a person or family and then reading all their facts and click through to other people is much more intuitive for those that haven't used the standard websites.

Hope this helps your family tree!

### Disclaimer
I've been told by people that I should add a disclaimer that this program DOES NOT privatize any information at all. I don't plan on writing a module for this on the Python code, but if I make this a Gramps add-on I will use their module to help detect living people and privatize that information. Keeping information private is up to you, password/permission protect any Wiki files you want to upload to the internet if you choose to do so. I am not responsible for anything related to data or AI if you choose to use LLM generation. The Wiki files are generated on your computer and no family data is sent anywhere unless you choose to share it. If your GEDCOM file links to photos, they are downloaded from the sites it names, which can see those requests; use `--no-photos` to prevent that. Places are looked up in a list that comes with the program, so they are not sent anywhere either. LLM generation is done locally using Ollama and data does not leave the computer, please refer to Ollama & Meta LLama for more information. 

## Link to example Royal Family Tree Wiki
https://wade.dev/royaltreewiki/index.html

## Requirements
- [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs Python and everything else for you

## Usage

```bash
git clone https://github.com/nkwade/gedcom2wiki.git
cd gedcom2wiki
uv run gedcom2wiki examples/royal92.ged
```

This writes the site to `out/` and prints a link to open it in your browser. The site is plain files, so it works straight from disk and can be uploaded to any web host.

| Option | Effect |
|---|---|
| `-o`, `--output FOLDER` | Write the site to this folder (default: `out`) |
| `--no-validate` | Leave out the data validation report and the warnings on pages |
| `--no-photos` | Do not download the photos the file links to |
| `--llm` | Write a biography for everyone with a local LLM, see below |
| `--llm-model NAME` | The Ollama model to use (default: `llama3.1:8b`) |
| `-v`, `--verbose` | Print more about each step, including unknown tags |

Photos are saved in the output's `assets/` folder and are not downloaded again on later runs. Links in GEDCOM exports often expire, so keep that folder.

## Map
A place is found by the names in it, from the country down to the state, county and town. If a town is not known in the area you named, the pin goes on that area and never on a town of the same name elsewhere. Positions in the GEDCOM file (`MAP`, `LATI` and `LONG`) are used first. Hollow pins are approximate, and places that were not found are listed below the map. A place with only one name, such as "Claremont", can still end up in the wrong town. Writing the state or country after it, or adding its position in your family tree program, fixes that. Towns with fewer than about 1,000 people are not in the list.

Place positions come from [GeoNames](https://www.geonames.org/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) and the outlines of countries from [Natural Earth](https://www.naturalearthdata.com/).

## LLM Biography Generation
Install [Ollama](https://ollama.com/download) and make sure it is running, then:

```bash
uv sync --extra llm
uv run gedcom2wiki examples/royal92.ged --llm
```

The model is downloaded the first time. Every person takes from a few seconds to a minute depending on your computer and model, so a large tree can take many hours.

Another disclaimer: I am not responsible for any data given to the model, output from any AI models, ensuring compatibility, costs incurred with running a GPU intensive task like this, or anything related to LLM biography generation. This is purely a tool that you can choose to incorporate or not.

## Development

```bash
uv sync --all-extras
uv run ruff check && uv run ruff format --check && uv run ty check && uv run pytest
```

- `src/gedcom2wiki/gedcom/` reads the file into a `FamilyTree`
- `validation.py`, `estimates.py`, `timeline.py`, `places.py`, `photos.py` and `biography.py` work on that tree
- `gazetteer.py` finds where a place is
- `src/gedcom2wiki/site/` turns it into pages, with the templates, styles and scripts
- `tools/build_gazetteer.py` makes the list of places from GeoNames files

The tests run some of the site's JavaScript in Node.js, which `uv sync` installs.

## Example Images Of Wiki
![A person page with an opening paragraph and timeline](docs/person.png)
![The places page with a map](docs/places.png)
![The interactive tree](docs/tree.png)
![How two people are related](docs/related.png)

## Support

I (nkwade) should be paying attention to any Github pull requests, but reach out to gedcom@wade.dev to get in contact with me personally about this project.
