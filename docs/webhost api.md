# API Guide

Randopolis exposes a WebHost API through HTTP endpoints. The API is still evolving, so clients should handle errors and response fields defensively. This fork retains Archipelago route and protocol identifiers where they are part of the existing interface.

For the public Randopolis WebHost, requests use `https://randopolis.fr/api/<endpoint>`. Replace that base URL with the address of the WebHost you are using if it is self-hosted.

Responses use JSON objects or arrays. The paths below are relative to `/api`.
Keep the session cookie when you generate a seed and want to list it later.

## Endpoints
- Datapackage API
    - [`/datapackage`](#datapackage)
    - [`/datapackage/<string:checksum>`](#datapackagestringchecksum)
    - [`/datapackage_checksum`](#datapackagechecksum)
- Generation API
    - [`/generate`](#generate)
    - [`/status/<suuid:seed>`](#status)
- Room API
    - [`/room_status/<suuid:room_id>`](#roomstatus)
- Tracker API
    - [`/tracker/<suuid:tracker>`](#tracker)
    - [`/static_tracker/<suuid:tracker>`](#statictracker)
    - [`/slot_data_tracker/<suuid:tracker>`](#slotdatatracker)
- User API
    - [`/get_rooms`](#getrooms)
    - [`/get_seeds`](#getseeds)

## API Data Caching
Randopolis caches some responses. Check the cache interval for each endpoint before polling.
A WebHost can override the default timeout or disable caching. Static data generally changes less often than player progress.

## Datapackage Endpoints
Use the datapackage to map Archipelago item and location IDs to names. For an existing room,
use the game's checksum from that room to request the correct version.

### `/datapackage`
<a name="datapackage"></a>

Fetches the current datapackage from the WebHost.  
**Cache timer** – WebHost default (`CACHE_DEFAULT_TIMEOUT`)

The `games` object maps each game loaded on this WebHost to its data.
Each game will have:
- A checksum `checksum`
- A dict of item groups `item_name_groups`
- Item name to AP ID dict `item_name_to_id`
- A dict of location groups `location_name_groups`
- Location name to AP ID dict `location_name_to_id`

Example:
```json
{
    "games": {
        ...
        "Clique": {
            "checksum": "0271f7a80b44ba72187f92815c2bc8669cb464c7",
            "item_name_groups": {
                "Everything": [
                    "A Cool Filler Item (No Satisfaction Guaranteed)",
                    "Button Activation",
                    "Feeling of Satisfaction"
                ]
            },
            "item_name_to_id": {
                "A Cool Filler Item (No Satisfaction Guaranteed)": 69696967,
                "Button Activation": 69696968,
                "Feeling of Satisfaction": 69696969
            },
            "location_name_groups": {
                "Everywhere": [
                    "The Big Red Button",
                    "The Item on the Desk"
                ]
            },
            "location_name_to_id": {
                "The Big Red Button": 69696969,
                "The Item on the Desk": 69696968
            }
        },
        ...
    }
}
```

### `/datapackage/<string:checksum>`
<a name="datapackagestringchecksum"></a>

Fetches a single datapackage by checksum.  
**Cache timer** – 3,600 seconds

Returns a dict of the game's data with:
- A checksum `checksum`
- A dict of item groups `item_name_groups`
- Item name to AP ID dict `item_name_to_id`
- A dict of location groups `location_name_groups`
- Location name to AP ID dict `location_name_to_id`

Its format will be identical to the whole-datapackage endpoint (`/datapackage`), except you'll only be returned the single game's data in a dict.

### `/datapackage_checksum`
<a name="datapackagechecksum"></a>

Fetches the checksums of the current static datapackages on the WebHost.  
**Cache timer** – WebHost default (`CACHE_DEFAULT_TIMEOUT`)

The response maps each game loaded on this WebHost to its checksum.
Example:
```json
{
...
"Factorio":"a699194a9589db3ebc0d821915864b422c782f44",
...
}
```


## Generation Endpoint
### `/generate`
<a name="generate"></a>

Send a **POST** request with a YAML file, a ZIP containing YAMLs, or a JSON object with a `weights` key.
Choose **one** of the following Python examples. Both use the `requests` library.

#### With a file

```python
import requests

session = requests.Session()
with open("Games.zip", "rb") as archive:
    response = session.post("https://randopolis.fr/api/generate", files={"file": archive}, timeout=60)
response.raise_for_status()
job = response.json()
```

#### With JSON

```python
import requests

session = requests.Session()
players = {"Test": {"game": "Factorio", "name": "Test", "Factorio": {}}}
response = session.post("https://randopolis.fr/api/generate", json={"weights": players}, timeout=60)
response.raise_for_status()
job = response.json()
```

#### Generation response

A **201** from `/generate` means the request was queued. Check `job["wait_api_url"]`
for the [generation status](#status) before downloading the seed. The response includes the following fields.

- The UUID of the generation `detail`
- The SUUID of the generation `encoded`
- The response text `text`
- The page that will resolve to the seed/room generation page once generation has completed `url`
- The API status page of the generation `wait_api_url` (see [Status Endpoint](#status))

Example:
```json
{
    "detail": "19878f16-5a58-4b76-aab7-d6bf38be9463",
    "encoded": "GYePFlpYS3aqt9a_OL6UYw",
    "text": "Generation of seed 19878f16-5a58-4b76-aab7-d6bf38be9463 started successfully.",
    "url": "https://randopolis.fr/wait/GYePFlpYS3aqt9a_OL6UYw",
    "wait_api_url": "https://randopolis.fr/api/status/GYePFlpYS3aqt9a_OL6UYw"
}
```

#### Generation errors

Read the `text` field on failure. A response may also include `detail`.

| HTTP status | Meaning |
| --- | --- |
| 400 | Missing or invalid options. When individual players fail validation, `detail` contains the results per player. |
| 409 | The request exceeds the server's slot limit. `detail` gives the maximum number of slots. |
| 500 | The server encountered an exception while processing the request. |

### `/status/<suuid:seed>`
<a name="status"></a>

Send **GET** requests to the returned `wait_api_url` at a reasonable interval while the job is in progress.
The status response is uncached and contains a `text` field.

| HTTP status | `text` | Next step |
| --- | --- | --- |
| 202 | `Generation running` | Wait before checking again. |
| 201 | `Generation done` | Open the `url` returned by `/generate`. |
| 404 | `Generation not found` | Check the seed identifier and WebHost address. |
| 500 | `Generation failed` | Open the job page for details. |

## Room Endpoints
Use the room ID from the Randopolis room URL. The seed ID and the tracker ID refer to different resources.
A stored `last_port` can be stale or nonpositive while the room is offline. Check the address and port
shown in the active room before connecting a client.

### `/room_status/<suuid:room_id>`  
<a name="roomstatus"></a>
**Cache timer** – None

Will provide a dict of room data with the following keys:
- Tracker SUUID (`tracker`)
- A list of players (`players`)
    - Each item containing a list with the Slot name and Game
- Last known hosted port (`last_port`)
- Last activity timestamp (`last_activity`)
- The room timeout counter (`timeout`)
- A list of downloads for files required for gameplay (`downloads`)
    - Each item is a dict containing the download URL and slot (`slot`, `download`)

Example:
```json
{
    "downloads": [
        {
            "download": "/slot_file/kK5fmxd8TfisU5Yp_eg/1",
            "slot": 1
        },
        {
            "download": "/slot_file/kK5fmxd8TfisU5Yp_eg/2",
            "slot": 2
        },
        {
            "download": "/slot_file/kK5fmxd8TfisU5Yp_eg/3",
            "slot": 3
        },
        {
            "download": "/slot_file/kK5fmxd8TfisU5Yp_eg/4",
            "slot": 4
        },
        {
            "download": "/slot_file/kK5fmxd8TfisU5Yp_eg/5",
            "slot": 5
        }
    ],
    "last_activity": "Fri, 18 Apr 2025 20:35:45 GMT",
    "last_port": 52122,
    "players": [
        [
            "Slot_Name_1",
            "Ocarina of Time"
        ],
        [
            "Slot_Name_2",
            "Ocarina of Time"
        ],
        [
            "Slot_Name_3",
            "Ocarina of Time"
        ],
        [
            "Slot_Name_4",
            "Ocarina of Time"
        ],
        [
            "Slot_Name_5",
            "Ocarina of Time"
        ]
    ],
    "timeout": 7200,
    "tracker": "2gVkMQgISGScA8wsvDZg5A"
}
```

## Tracker Endpoints
Endpoints to fetch information regarding players of an active WebHost room with the supplied tracker_ID. The tracker ID
can either be viewed while on a room tracker page, or from the [room's endpoint](#room-endpoints).

### `/tracker/<suuid:tracker>`
<a name="tracker"></a>
**Cache timer** – 60 seconds

Will provide a dict of tracker data with the following keys:

- A list of players current alias data (`aliases`)
  - Each item containing a dict with, their alias `alias`, their player number `player`, and their team `team`
  - `alias` will return `null` if there is no alias set
- A list of items each player has received as a [NetworkItem](network%20protocol.md#networkitem) (`player_items_received`)
  - Each item containing a dict with, a list of NetworkItems `items`, their player number `player`, their team `team`
- A list of checks done by each player as a list of the location id's (`player_checks_done`)
  - Each item containing a dict with, a list of checked location id's `locations`, their player number `player`, and their team `team`
- A list of the total number of checks done by all players (`total_checks_done`)
  - Each item will contain a dict with, the total checks done `checks_done`, and the team `team`  
- A list of [Hints](network%20protocol.md#hint) data that players have used or received (`hints`)
  - Each item containing a dict containing, a list of hint data `hints`, the player number `player`, and their team `team`
- A list containing the last activity time for each player, formatted in RFC 1123 format (`activity_timers`)
  - Each item containing, last activity time `time`, their player number `player`, and their team `team`
- A list containing the last connection time for each player, formatted in RFC 1123 format (`connection_timers`)
  - Each item containing, the time of their last connection `time`, their player number `player`, and their team `team`
- A list of the current [ClientStatus](network%20protocol.md#clientstatus) of each player (`player_status`)
  - Each item will contain, their status `status`, their player number `player`, and their team `team`

Example:
```json
{
  "aliases": [
    {
      "team": 0,
      "player": 1,
      "alias": "Incompetence"
    },
    {
      "team": 0,
      "player": 2,
      "alias": "Slot_Name_2"
    },
    {
      "team": 0,
      "player": 3,
      "alias": null
    },
  ],
  "player_items_received": [
    {
      "team": 0,
      "player": 1,
      "items": [
        [1, 1, 1, 0],
        [2, 2, 2, 1]
      ]
    },
    {
      "team": 0,
      "player": 2,
      "items": [
        [1, 1, 1, 2],
        [2, 2, 2, 0]
      ]
    }
  ],
  "player_checks_done": [
    {
      "team": 0,
      "player": 1,
      "locations": [
        1,
        2
      ]
    },
    {
      "team": 0,
      "player": 2,
      "locations": [
        1,
        2
      ]
    }
  ],
  "total_checks_done": [
    {
      "team": 0,
      "checks_done": 4
    }
  ],
  "hints": [
    {
      "team": 0,
      "player": 1,
      "hints": [
        [1, 2, 4, 6, 0, "", 4, 0]
      ]
    },
    {
      "team": 0,
      "player": 2,
      "hints": []
    }
  ],
  "activity_timers": [
    {
      "team": 0,
      "player": 1,
      "time": "Fri, 18 Apr 2025 20:35:45 GMT"
    },
    {
      "team": 0,
      "player": 2,
      "time": "Fri, 18 Apr 2025 20:42:46 GMT"
    }
  ],
  "connection_timers": [
    {
      "team": 0,
      "player": 1,
      "time": "Fri, 18 Apr 2025 20:38:25 GMT"
    },
    {
      "team": 0,
      "player": 2,
      "time": "Fri, 18 Apr 2025 21:03:00 GMT"
    }
  ],
  "player_status": [
    {
      "team": 0,
      "player": 1,
      "status": 0
    },
    {
      "team": 0,
      "player": 2,
      "status": 0
    }
  ]
}
```

### `/static_tracker/<suuid:tracker>`
<a name="statictracker"></a>
**Cache timer** – 300 seconds

Will provide a dict of static tracker data with the following keys:

- A list of item_link groups and their member players (`groups`)
  - Each item containing a dict with, the slot registering the group `slot`, the item_link name `name`, and a list of members `members`
- A dict of datapackage hashes for each game (`datapackage`)
  - Each item is a named dict of the game's name.
    - Each game contains two keys, the datapackage's checksum hash `checksum`, and the version `version`
  - This hash can then be sent to the datapackage API to receive the appropriate datapackage as necessary
- A list of number of checks found vs. total checks available per player (`player_locations_total`)
  - Each list item contains a dict with three keys, the total locations for that slot `total_locations`, their player number `player`, and their team `team`
  - Same logic as the multitracker template: found = len(player_checks_done.locations) / total = player_locations_total.total_locations (all available checks).
- The game each player is playing (`player_game`)
  - Provided as a list of objects with `team`, `player`, and `game`.

Example:
```json
{
  "groups": [
    {
      "slot": 5,
      "name": "testGroup",
      "members": [
        1,
        2
      ]
    },
    {
      "slot": 6,
      "name": "myCoolLink",
      "members": [
        3,
        4
      ]
    }
  ],
  "datapackage": {
    "Archipelago": {
      "checksum": "ac9141e9ad0318df2fa27da5f20c50a842afeecb"
    },
    "The Messenger": {
      "checksum": "6991cbcda7316b65bcb072667f3ee4c4cae71c0b"
    }
  },
  "player_locations_total": [
    {
      "player": 1,
      "team" : 0,
      "total_locations": 10
    },
    {
      "player": 2,
      "team" : 0,
      "total_locations": 20
    }
  ],
  "player_game": [
    {
      "team": 0,
      "player": 1,
      "game": "Archipelago"
    },
    {
      "team": 0,
      "player": 2,
      "game": "The Messenger"
    }
  ]
}
```

### `/slot_data_tracker/<suuid:tracker>`
<a name="slotdatatracker"></a>
Will provide a list of each player's slot_data.  
**Cache timer** – 300 seconds

Each list item will contain a dict with the player's data:
- player slot number `player`
- A named dict `slot_data` containing any set slot data for that player

Example:
```json
[
  {
    "player": 1,
    "slot_data": {
      "example_option": 1,
      "other_option": 3
    }
  },
  {
    "player": 2,
    "slot_data": {
      "example_option": 1,
      "other_option": 2
    }
  }
]
```

## User Endpoints
These endpoints return records owned by the current session. Reuse the same cookie jar across requests
(for example, `session.get("https://randopolis.fr/api/get_seeds", timeout=15)` after generating a seed).
A different browser or session may have an empty list.

### `/get_rooms`  
<a name="getrooms"></a>
Retrieves a list of all rooms owned by the current session.

**Cache timer** – None

Each list item will contain a dict with the room's details:
- Room SUUID (`room_id`)
- Seed SUUID (`seed_id`)
- Creation timestamp (`creation_time`)
- Last activity timestamp (`last_activity`)
- Last known AP port (`last_port`)
- Room timeout counter in seconds (`timeout`)
- Room tracker SUUID (`tracker`)

Example:
```json
[
    {
        "creation_time": "Fri, 18 Apr 2025 19:46:53 GMT",
        "last_activity": "Fri, 18 Apr 2025 21:16:02 GMT",
        "last_port": 52122,
        "room_id": "0D30FgQaRcWivFsw9o8qzw",
        "seed_id": "TFjiarBgTsCj5-Jbe8u33A",
        "timeout": 7200,
        "tracker": "52BycvJhRe6knrYH8v4bag"
    },
    {
        "creation_time": "Fri, 18 Apr 2025 20:36:42 GMT",
        "last_activity": "Fri, 18 Apr 2025 20:36:46 GMT",
        "last_port": 56884,
        "room_id": "LMCFchESSNyuqcY3GxkhwA",
        "seed_id": "CENtJMXCTGmkIYCzjB5Csg",
        "timeout": 7200,
        "tracker": "2gVkMQgISGScA8wsvDZg5A"
    }
]
```

### `/get_seeds`  
<a name="getseeds"></a>
Retrieves a list of all seeds owned by the current session.

**Cache timer** – None

Each item in the list will contain a dict with the seed's details:
- Seed SUUID (`seed_id`)
- Creation timestamp (`creation_time`)
- A list of player slots (`players`)
    - Each item in the list will contain a list of the slot name and game

Example:
```json
[
    {
        "creation_time": "Fri, 18 Apr 2025 19:46:52 GMT",
        "players": [
            [
                "Slot_Name_1",
                "Ocarina of Time"
            ],
            [
                "Slot_Name_2",
                "Ocarina of Time"
            ],
            [
                "Slot_Name_3",
                "Ocarina of Time"
            ],
            [
                "Slot_Name_4",
                "Ocarina of Time"
            ],
            [
                "Slot_Name_5",
                "Ocarina of Time"
            ]
        ],
        "seed_id": "CENtJMXCTGmkIYCzjB5Csg"
    },
    {
        "creation_time": "Fri, 18 Apr 2025 20:36:39 GMT",
        "players": [
            [
                "Slot_Name_1",
                "Clique"
            ],
            [
                "Slot_Name_2",
                "Clique"
            ],
            [
                "Slot_Name_3",
                "Clique"
            ],
            [
                "Slot_Name_4",
                "Archipelago"
            ]
        ],
        "seed_id": "TFjiarBgTsCj5-Jbe8u33A"
    }
]
```
