# Paper trading bot — setup from a phone

This runs the SPY 0DTE credit spread test on your Alpaca paper account.
It runs on GitHub's servers. Your laptop can stay off. You do not need to send a message each day.

It runs twice on each trading day, New York time:
- about 09:55 — opens one spread
- about 15:45 — closes it

The $35 stop is a real order at Alpaca, so it works even if a run is late.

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

## Step 3 — add the schedule
1. Tap **Add file** → **Create new file**.
2. In the file name box type exactly: `.github/workflows/trade.yml`
3. Paste the content of `workflow-trade.yml` (also in this chat).
4. Tap **Commit changes**.

## Step 4 — add your keys
1. In the repository tap **Settings** → **Secrets and variables** → **Actions**.
2. Tap **New repository secret**.
3. Name: `APCA_API_KEY_ID`. Value: your paper key ID. Tap **Add secret**.
4. Tap **New repository secret** again.
5. Name: `APCA_API_SECRET_KEY`. Value: your paper secret key. Tap **Add secret**.

The keys are stored encrypted by GitHub. They are not in the code.

## Step 5 — test it now
1. Tap the **Actions** tab → **paper trade** → **Run workflow**.
2. In the box type `status` and tap **Run workflow**.
3. Open the run and read the output. It must show `equity $300`.

## After that
- You do not need to do anything. The schedule runs by itself.
- To see the result, open **Actions** and read the last run.
- To see the month so far, run the workflow with `report`.
- To close a trade by hand, run the workflow with `close --force`.

## Two things to know
- GitHub can start a run a few minutes late. The bot checks the clock itself and
  does nothing if it is outside the entry or close window.
- The times above are for winter time. After 8 March 2027, change `14,15` to `13,14`
  and `20` to `19` in the schedule lines of `trade.yml`.

## If something goes wrong
- A failed run sends you an email from GitHub.
- The trade log is saved in the repository as `paper_log.csv`.
- Your Alpaca dashboard always shows the true balance and any open position.
