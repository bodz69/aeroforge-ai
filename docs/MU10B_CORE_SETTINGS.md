# MU10b · Cấu hình máy bay

Codex wrote the configurator, its tests and this note for K6. The Vietnamese tab at
`/aero/#cau-hinh` uses the installed AeroForge Core registry. Everything runs in
simulation. The tab has no hardware transport, model request or mission submission.
Saved values never enter the mission contract, verifier or admission path.

## Using the page

Pick a vehicle and a group, or search for a description such as “gió”, “pin” or
“mất sóng”. The registry supplies the descriptions, units, limits and choices.
Short Vietnamese hints add everyday search terms. The change count opens a list
of edits. Selecting a change or a problem focuses the control. A field can be
reset separately. “Về mặc định” resets the entire parameter set.

“Kiểm tra” uses the same rules as the Core. Testing, saving and reading history
use the existing dashboard access token. Give each saved revision a name.
The JSON file contains only the vehicle, loss-of-contact option and overrides.
Importing it cannot certify a flight. The browser follows the system theme.

## HTTP and storage

* Public `GET /api/aero/core/params` returns the groups, vehicles, release, site
  and simulated time of radio loss.
* Public `POST /api/aero/core/params/check` accepts an object such as
  `{"vehicle":"quad_x_2kg","overrides":{"NAV_CLIMB_MPS":2},"link_loss":false}`.
  Only overrides are required. Errors and warnings include affected names and
  the original Vietnamese message. Parameter errors return 200 on this route.
* Authenticated `POST /api/aero/core/params/try` accepts the same body. Errors
  return 400 before enqueueing. The usual five-request queue limit applies.
  Poll `GET /api/aero/requests/{request_id}` after 202. The learner handles
  this request directly in sim6 without selecting a model or skill format.
* Authenticated `POST /api/aero/core/params/sets` adds a name of 1–80 characters.
  Migration 015 stores immutable snapshots with the server identity, UTC time
  and last finished attempt for the exact inputs. The SHA-256 digest covers the
  canonical overrides, vehicle, site, Core release and loss-of-contact option.
  Only a matching successful pair earns “đã bay thử”. Save again after a trial
  to retain a new snapshot. Authenticated `GET` on the same path shows the
  latest 30 revisions. All three POST routes limit the body to 16 KiB.

## Development comparison

Both runs start fresh with seed 3, wind 3 m/s north and 2 m/s west, gust time
constant 2 s and gust deviation 0.35 m/s. The first uses defaults. The second
passes the reviewed values to the controller, flight gate and simulator motor
idle setting. At 4 m altitude the aircraft follows a 12 m square at 3 m/s,
north first. Optional radio loss begins at 15.5 s. The time limit is 120 s per run.

At 400 Hz the recorder measures distance to the nearest finite side, maximum
travel beyond a turn along the incoming heading, and energy from voltage times
current. The chart samples north/east coordinates every 0.2 s. Landing error
is the final horizontal distance from home after touchdown and motor shutdown.
A refused takeoff or an unfinished landing has no landing error.

Both flights must take off, land disarmed at home and stay within route tolerance.
In normal flight the true positions must visit the three corners in order.
In the radio-loss scenario the Core must detect the loss. Distance and height
tolerances come from `policies/uav_verifier.v2.json`. This local comparison
does not confer mission approval.
