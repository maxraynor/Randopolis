# Triage Role Expectations

Start with the [Randopolis issues](https://github.com/maxraynor/Randopolis/issues) and find out which part
of the project is affected. A report that mentions Archipelago can still describe a Randopolis problem.

## Access Permissions

Use the actions available to your account in this repository. Leave a comment with your findings if you cannot
apply a label or update the report directly. The [Archipelago triage guide](https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/triage%20role%20expectations.md)
describes the upstream project’s own roles and procedures.

## Expectations

1. Ask for the version, platform and smallest set of steps that reproduces the problem.
   Remove identifying information from examples. Avoid requesting a full log, room link, session code or ROM.
2. Check for an existing report. If the symptoms match, link the earlier issue and record any new evidence.
3. Identify the affected component and explain which checks were performed. If the cause is uncertain, say so.
   The [contribution guide](contributing.md) lists tests for each area.

| Report | Useful details |
| --- | --- |
| A room opens the wrong program | Which link was clicked, the Windows association, and whether Randopolis was closed, running or minimized. |
| A game is missing | The game and APWorld version, the installation used and whether it appears in the launcher, the WebHost or both. |
| Generation fails | The generation step, a minimal YAML and the relevant error message with personal details removed. |
| Hosting or tracking fails | Whether a local server or the WebHost was used, the client involved and the last action that worked. |
| A page or dialog is unreadable | Screen size, display scaling, operating system, browser if applicable and a cropped screenshot. |

## Labeling

The repository’s [labeler configuration](../.github/labeler.yml) defines rules for `affects: core`,
`affects: webhost` and `is: documentation`. Check the actual changes before assigning a component.
For example, a room link can be wrong in the HTML, in the Windows association or in the launcher itself.

For game-specific issues, see [world maintenance](world%20maintainer.md). If an issue belongs to another
project, explain what you verified and direct the reporter to the appropriate maintainer.
Do not forward private attachments or post on the reporter’s behalf.
