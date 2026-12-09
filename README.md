# Paper trading bot — setup from a phone

This runs the SPY 0DTE credit spread test on your Alpaca paper account.
It runs on GitHub's servers. Your laptop can stay off and closed. You do not need to
send a message each day.

## The two jobs

**1. `paper trade - open and close`** (`trade.yml`)
- about 09:55 New York — opens one spread
- about 15:45 New York — closes it

**2. `paper trade - watch and log`** (`watch.yml`)
- every 1 hour from 10:00 to 16:00 New York
- writes the open profit or loss to `pnl_log.csv`
- closes the spread at once if the stop is hit

The stop is not a resting order, because Alpaca does not take a stop order on a spread.
The watch job checks the stop every 1 hour instead.

This hourly test runs until 4PM New York today (9 Dec 2026). After the 4PM run it
turns itself off, to save GitHub minutes. To run it again later, open **Actions** →
**paper trade - watch and log** → **Enable workflow**.

If the hourly job is off, the $35 stop is checked only at the 3:45PM close, not
during the day.

## The two files it writes
- `paper_log.csv` — one row when a spread opens, one row when it closes, with the P/L.
- `pnl_log.csv` — one row every 1 hour while a spread is open: credit, cost to close,
  open P/L, the stop level and what it did.

## What you need
- A GitHub account (free).
- The two Alpaca paper keys you already have.

## Step 1 — make the repository
1. Open github.com on your phone and sign in.
2. Tap **+** (top right) → **New repository**.
3. Name it `paperbot`. Choose **Private**. Tap **Create repository**.

## Step 2 — add the program
1. In the new repository tap **Add file** → **Upload files**.
2. Upload `trade.py` (download it from this chat first).
3. Tap **Commit changes**.

## Step 3 — add the two schedules
For each file below: tap **Add file** → **Create new file**, type the exact name in the
file name box, paste the content, then tap **Commit changes**.

| File name | Content |
| --- | --- |
| `.github/workflows/trade.yml` | `workflow-trade.yml` from this chat |
| `.github/workflows/watch.yml` | `workflow-watch.yml` from this chat |

## Step 4 — add your keys
1. In the repository tap **Settings** → **Secrets and variables** → **Actions**.
2. Tap **New repository secret**.
3. Name: `APCA_API_KEY_ID`. Value: your paper key ID. Tap **Add secret**.
4. Tap **New repository secret** again.
5. Name: `APCA_API_SECRET_KEY`. Value: your paper secret key. Tap **Add secret**.

The keys are stored encrypted by GitHub. They are not in the code.

## Step 5 — test it now
1. Tap the **Actions** tab → **paper trade - open and close** → **Run workflow**.
2. In the box type `status` and tap **Run workflow**.
3. Open the run and read the output. It must show `equity $300`.

## After that
- You do not need to do anything. The schedules run by themselves.
- To see the result, open **Actions** and read the last run.
- To see the month so far, run the first workflow with `report`.
- To close a trade by hand, run the first workflow with `close --force`.

## Three things to know
- GitHub can start a run a few minutes late. The bot checks the clock itself and
  does nothing if it is outside the entry or close window.
- GitHub's free plan gives 2,000 minutes a month for a private repository. The 5-minute
  job used about 1,200 of them. The hourly job uses about 200 and turns itself off after
  the 4PM run today. The open and close job uses about 40.
- The times above are for winter time. After 8 March 2027, change `14` to `13`,
  `15-21` to `14-20` and `20` to `19` in the schedule lines.

## If something goes wrong
- A failed run sends you an email from GitHub.
- Your Alpaca dashboard always shows the true balance and any open position.
