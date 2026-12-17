# FASTag Toll Plaza Simulator

A small Python simulation of a FASTag toll plaza. It issues tags, charges tolls at a barrier, and keeps a transaction log in a local SQLite file. It uses only the standard library.

This is a simulation. It does not connect to RFID readers, NPCI/NETC or any bank.

## Run

Requires Python 3.

```
python fastag.py --demo    # scripted scenario, runs in memory
python fastag.py           # interactive menu, saves to fastag.db
```

## Features

- Issue a tag to a plate number with an owner, vehicle class and opening balance
- Recharge a tag, and blacklist or unblacklist it
- Look up a tag by tag ID or plate number
- Barrier check: the tag must exist, not be blacklisted, match the detected vehicle class and have enough balance. If any check fails the barrier stays closed and the reason is printed
- 50% discount on a return pass at the same plaza within 24 hours
- Low-balance alert below Rs 100
- Per-tag statement and per-plaza collection report

## Vehicle classes and rates

| Class  | Description                  | Toll (Rs) |
|--------|------------------------------|-----------|
| CAR    | Car / Jeep / Van             | 85        |
| LCV    | Light commercial vehicle     | 140       |
| BUS    | Bus / Truck (2 axle)         | 290       |
| TRUCK3 | 3-axle commercial            | 315       |
| HCM    | Heavy construction machinery | 455       |
| OSV    | Oversized vehicle (7+ axle)  | 555       |

These amounts are placeholders. Edit the `RATES` table in `fastag.py` to change them.

## Settings

Constants at the top of `fastag.py`: `MIN_BALANCE`, `RETURN_WINDOW_H` and `RETURN_DISCOUNT`.

## Data

The interactive mode stores data in `fastag.db` in the current folder. It is listed in `.gitignore`.
