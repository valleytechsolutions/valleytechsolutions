# Profile maintenance

The README keeps the animated Valleytech / Black Wire banner, clickable guide pinout banner, project links and latest uploads. Keep all links public and never add private repository details or credentials.

## YouTube updates

`Profile stats and latest uploads` runs every six hours at minute 17 and can be started manually from Actions. Changes to its workflow, updaters or tests also run it; generated data commits do not retrigger it. It reads the public channel feed; it does not upload or publish videos.

YouTube intermittently returns HTTP 404 for a working channel feed. The old workflow had no retries and reported these brief outages as failures. YouTube also emits a UC-less channel ID at feed level and the full UC-prefixed ID in video entries. Both exact forms of our configured channel are accepted; other channels are rejected. The updater uses four bounded attempts, validates the channel and video identifiers, escapes titles and changes only the marked video block. The first link is now on a separate line from its marker, fixing the raw Markdown that previously appeared on the profile.

If the feed is unavailable, the last good list stays in place. Runs within 72 hours of the last successful check finish with a warning and a step summary. If the outage lasts longer, the job fails so persistent problems still get attention. No notification preferences are disabled. `assets/youtube.json` records the public feed's last successful check and entries.

Run `python3 -m unittest discover -s tests` before changing the updater. The workflow runs these tests too. README marker/configuration errors fail immediately, and concurrent refreshes are serialized.

## GitHub stats

`scripts/update_stats.py` reads the public GitHub profile and every page of its owned repositories. The strip counts followers, original public repositories, and the stars and forks those repositories have received. The directory includes every owned public repository, labels forks, and sorts by descending stars with alphabetical ties. An incomplete API response preserves the previous stats. Each updater can publish its latest data when the other service is down.

## Wardriving stats

The same six-hour workflow checks the public WDGWars and WiGLE cards separately. Run `python3 -m scripts.update_wardriving` from the repository root to refresh them locally. The script checks the WDGWars account and SVG structure, and verifies the WiGLE PNG dimensions and integrity. Keep the literal plus sign in the WiGLE image URL.

The README links to copies in `assets/wdgwars.svg` and `assets/wigle.png`. Each URL includes a hash of that image so a changed score gets a fresh URL. The WiGLE badge displays at twice its original width. If a download fails or a card is invalid, the workflow keeps its previous copy, publishes any other successful updates and reports the failure in Actions.

## Contributions

The Contributions block uses GitHub's public pull request search for work authored by this account in other owners' repositories. The counters open those searches directly. The expandable list shows the most recently updated open pull request from up to four distinct repositories. Run `python3 -m scripts.update_contributions` from the repository root to refresh it. An unavailable or incomplete search preserves the last published block. The featured merged contributions are selected in the README.

## Visuals and links

The banner honors reduced-motion preferences; original logos remain unchanged. Social links, badges and the contribution snake remain in place. GitHub renders the Markdown, so verify the published profile after an edit, including the first YouTube link.
