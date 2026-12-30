# Converting Bet Angel rules to a Flumine strategy

Suggested instructions to give a coding agent (or to follow yourself) when
you want your Bet Angel Guardian automation files (`.baf`) to run as
Flumine strategies. They describe a method, not a strategy. Use
`baf_explorer.py` from this repository for steps 1 to 3.

**All of this is at your own risk.** Automated betting can lose money
quickly, and a conversion that is slightly wrong bets differently from your
rules without saying so. Read [TERMS.md](TERMS.md) first.

```text
Goal: convert my Bet Angel Guardian automation files (.baf) into Flumine
strategies that bet the same way, and prove it before anything can bet.

1. Read the files as text. A .baf file is plain text, one value per line:
   a short header ending in the rule count; per rule, a block of settings
   ending in the condition count, then the conditions, then a trailing
   block (it appears to hold display, alert and export settings; check).
   Each condition is: type, on-screen
   description, number of parameter lines, parameters. The format is
   undocumented and may differ by Bet Angel version, so work the layout
   out from my files; do not assume line counts.

2. Decode strictly. Give every line a known meaning or pin it to the exact
   value seen. Stop with the line number on anything else. Never skip an
   unknown line: it may be a betting setting. Rebuild each condition's
   description from what you decoded and refuse the file if it differs
   from the description stored in the file.

3. Ask me for screenshots only where needed. For every line you cannot tie
   to a setting, ask for a screenshot of that rule in the Bet Angel rules
   editor. Changing one setting in Bet Angel and saving a second copy of
   the file shows which line moved.

4. Ask me about everything outside the file: which markets I load into
   Guardian and how I choose them, the Guardian refresh interval and how
   many markets are loaded, my account currency, and anything I do by hand.

5. Convert to a data format, not to code. Write the rules as JSON and
   build one Flumine strategy that runs any such file. Regenerate the JSON
   from the .baf; never edit it by hand. Test that the two stay in step.

6. Get Bet Angel's semantics right before trusting any result. Treat
   these as things to check against my own Bet Angel, not as settled:
   - Confirm with me exactly what each staking type, bet type and action
     type in my files means; do not assume from the name.
   - Confirm the scope of every condition type: one selection or the whole
     market, this rule's bets or every bet on the account.
   - Confirm the order rules run in, what each rule remembers per market,
     and when each action takes effect relative to the others.
   - Bet Angel appears to look at each market in turn, not on every price
     update. A replay that looks on every update may bet far more often.

7. Test against history. Use Betfair historic stream files (the PRO tar
   files) in Flumine's simulation. Amounts in those files are in pounds
   whatever the account's currency: check what currency the amounts in my
   rules are in. Compare market by
   market with my real cleared bets for the same period: which markets
   were bet, how many bets, what sizes. Leave out any market I touched by
   hand. Explain every class of difference before trusting a profit figure.

8. Safety. Until I say so in writing, the code must be unable to send a
   bet: paper trading only, with a test that proves it. Never print or
   commit my Betfair password, application key, session token or
   certificates. Keep my real bets and results out of version control.

9. Finish with a live trial. Run record-only beside Guardian for a short,
   closely watched period on the same markets and compare bet for bet
   before going live.
```

## What a replay can and cannot tell you

- A replay of historic files can show whether, for the period tested,
  your converted rules bet in broadly the same markets, about as often,
  and at similar prices and sizes as you really did.
- It cannot show bet-for-bet timing. Your own past bets are in the historic
  data, and the moment Guardian looked at each market is not recorded.
  Only a live side-by-side run settles that.
- A delayed application key is no use for that live comparison: prices
  arrive too seldom.
