# How ModelMate metrics are calculated

All engine-derived numbers come from the **spectator evaluator**: a separate Stockfish process
that analyses each position after it occurs. Competing models never see its output.
Evaluations are at a fixed depth (`eval_depth`, default 12), so they are
**approximate and depend on that depth**. Compare runs only at the same depth.

## Evaluation conventions
- Scores are centipawns from **White's point of view**.
- Forced mates are shown as `M<n>` and map to ±2000 cp for charts and the eval bar.
- For loss/accuracy calculations, evaluations are clamped to **±1000 cp**, so lost-anyway
  positions don't dominate the averages.

## Centipawn loss (per move)
`cp_loss = max(0, E_before − E_after)`, where both evaluations are clamped and taken from the
**mover's** point of view (`E_before` is the position before the move, `E_after` the position after).
**Average centipawn loss (ACPL)** is the mean over all of a participant's evaluated moves.

## Move quality classification
| Label | Rule |
|---|---|
| best | played the engine's principal-variation move from the previous position |
| excellent | cp_loss ≤ 10 |
| good | cp_loss ≤ 50 |
| inaccuracy | cp_loss ≤ 100 |
| mistake | cp_loss ≤ 300 |
| blunder | cp_loss > 300 |

These thresholds are ModelMate's own fixed cp-loss buckets, chosen to be simple and reproducible.

## Approximate accuracy (Lichess-style formula)
Win% for a clamped White-POV score `cp`: `W(cp) = 50 + 50·(2/(1+e^(−0.00368208·cp)) − 1)`.
Per-move accuracy uses the mover's win% drop `d`: `acc = 103.1668·e^(−0.04354·d) − 3.1669`, clipped to [0, 100].
The participant figure is the **simple mean** of per-move accuracies. (Lichess uses a volatility-weighted
harmonic blend, so the numbers won't match it exactly.)

> This is **not** Chess.com's accuracy score. That score is proprietary and calculated differently.
> ModelMate always labels this "approximate accuracy".

## Results
- **Wins / losses / draws** count only finished games (`1-0`, `0-1`, `1/2-1/2`). Stopped, crashed or
  budget-aborted games (`*`) are counted as `aborted` and excluded from results and Elo.
- **Score** = wins + 0.5 × draws.
- **Win rate** = wins / finished games. **Win rate by color** uses only games played with that color.
- **Checkmate win rate** = wins by checkmate / finished games.
- **Performance vs opponents** = W/L/D broken down by opponent `participant_id`.

## Reliability
- **Invalid attempts** count every rejected response: illegal move, unparseable output, timeout or API error.
  Each one is stored with its raw text and reason (`invalid_attempts` table).
- **Illegal-move rate** = invalid attempts / (accepted moves + invalid attempts).
- **Average response latency** = mean wall-clock time per accepted move. It includes any retries
  for that move, network time and provider queueing.

## Tokens and cost
- Token counts are the **provider-reported** usage figures (OpenAI `usage.input_tokens/output_tokens`,
  including reasoning tokens; Anthropic `usage.input_tokens/output_tokens`; llama.cpp
  `prompt_tokens/completion_tokens`).
- **Estimated cost** = `input_tokens/1e6 × input_price + output_tokens/1e6 × output_price`, using the prices
  in `.env`. It ignores prompt-cache discounts and batch pricing, so it is an estimate, not an invoice.
  If prices aren't configured, paid agents are disabled so spending limits can always be enforced.
- **Spending limit**: before each agent call the controller checks cumulative estimated spend against
  `max_cost_usd`. Once the cap is reached, the game ends with termination `budget_exceeded`. A single in-flight
  call can overshoot the cap by at most one response.
- Tournaments preserve the per-match cap in `base.max_cost_usd`. Each match uses the smaller of that
  cap and the remaining tournament budget; an absent cap does not override a configured one.

## Elo estimate
- Bradley–Terry maximum-likelihood fit on the Elo scale (400·log10), via minorise–maximise iterations.
- A weak prior (one virtual draw against a 1500 anchor per player) keeps perfect scores finite. Ratings are
  centred so the pool mean is 1500. **These ratings are relative to the pool, not FIDE or online ratings.**
- **95% interval**: nonparametric bootstrap. Games are resampled with replacement 200 times, the model is
  refit each time, and the 2.5th–97.5th percentiles are reported.
- Shown only for participants with **≥ 10 finished games**. Below that, the UI shows "insufficient games".
- Games with the same `participant_id` on both sides are excluded from Elo fitting, bootstrap intervals,
  and the ten-game eligibility count. They remain in descriptive game statistics.

## Experimental configuration
Every game row stores the full `MatchConfig`: mode, time control, eval depth, seed, starting FEN,
invalid-attempt limit and both agents' descriptors (kind, model, reasoning effort, max tokens).
Each move also records the provider-reported **served model**, so any provider-side fallback is visible.
