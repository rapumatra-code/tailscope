# TailScope demo video script (≤3:00, English narration)

Record your screen (terminal + browser) at 1080p. Speak the lines below;
timings are targets, total ≈2:40.

**0:00–0:20 — Hook.** Show README/title.
> "Long-tail Solana tokens are where people get hurt: thin liquidity, active
> mint authorities, concentrated holders. TailScope is a due-diligence agent
> that scores those risks from CoinGecko data plus Solana onchain state —
> with every number sourced. Data by CoinGecko."

**0:20–0:50 — One-command demo.** Run `python3 -m tailscope demo`, then open
`out/demo/dashboard.html`.
> "Zero dependencies — Python standard library only. The offline demo uses
> real CoinGecko data recorded on December 7th, clearly labelled. Jupiter
> scores 53 out of 100: liquid, but still 89 percent below its all-time
> high, and TailScope flags exactly that."

**0:50–1:30 — Live report by mint.** Run
`python3 -m tailscope report JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN`
(or `report JUP`). Scroll the memo.
> "Live mode resolves a ticker or a raw Solana mint through CoinGecko,
> pulls market data, the 30-day chart, and category peers, then checks the
> mint account on Solana: mint and freeze authority, supply, and top-holder
> concentration. If the RPC is unreachable it says so — it never invents
> numbers. Every figure cites its endpoint and timestamp in the JSON
> evidence bundle."

**1:30–2:00 — Why it moved + watch.** Run
`python3 -m tailscope watch JUP RAY BONK --threshold 3`.
> "Watch mode flags sharp moves and explains them: idiosyncratic versus
> sector-wide, using the category median from CoinGecko, plus volume-spike
> and turnover checks."

**2:00–2:30 — Solana Action.** Run `python3 -m tailscope serve`, open
`/api/actions/diligence?mint=...` and the dashboard.
> "The server also exposes a Solana Actions endpoint, so a Blink can offer
> 'Run due diligence' for any mint — read-only, no wallet signing, no
> transactions."

**2:30–2:50 — Close.** Show tests passing: `python3 -m unittest discover -s tests`.
> "Transparent rules, sourced data, honest degradation. TailScope: grounded
> due diligence for the Solana long tail. Data by CoinGecko."
