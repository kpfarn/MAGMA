# Capstone demo: PageRank lead-lag

Research backend plus a one-command FastAPI dashboard.

```bash
python3 -m venv venv
venv/bin/pip install -r backend/requirements.txt
make universe100   # optional: rebuild the packaged 100-name demo snapshot
make demo-assets   # optional: precompute leaderboard snapshots + rank history
make demo          # build if needed, then serve on :8000
```

Open <http://127.0.0.1:8000>. The page starts with a validation warning, then
shows the 100-name PageRank leaderboard, an SVG lead-lag network (top 30),
monthly rank movers, graph+classic research candidates, the graph-feature
ablation, a causal-resilience beta panel, a future-link beta panel, a
diffusion beta panel, walk-forward baselines, and the architecture/roadmap
panel. The panel includes a method map: causal resilience, future link, and
diffusion are all in beta. The table has search, role/sector filters, sorting,
one-month rank change, row click/keyboard focus, and CSV export. See
[`backend/README.md`](backend/README.md) for endpoints, data regeneration, and
caveats.

For the long-only recommendation gate:

```bash
make recommend   # top-20 monthly vs equal-weight; writes data/demo/recommendations.*
make ablation    # baseline vs classic+graph vs graph-only on the 100-name demo
make resilience  # market-shock exposure beta; writes data/demo/resilience.*
make future-link # retention + formation link models; writes data/demo/future_link.*
make diffusion   # 20 shock scenarios → directed cascade; writes data/demo/diffusion.*
make heads-eval  # 3-head return/risk ablation + chart in .local/heads_ablation.png
make delisting   # total-loss-on-death overlay for unpriceable index members
```

Current read: the 592-name top-20 book fails the buy-list gate. On the
100-name demo, graph features improve the classic ranker and produce a
positive raw excess return, but the graph+classic book still trails
equal-weight on Sharpe, volatility, drawdown, and hit rate. The first screen is
in `data/demo/ablation.md`; it is not a validated buy list. The causal-resilience
beta is in `data/demo/resilience.md`; it is a graph proxy, not identified
causal effect.

The 592-name benchmark now carries a **total-loss-on-death overlay** for 235
unpriceable index members: 223 exits lose 100% at death and 12 still-current
names are held at 0%. The drag is `-2.52%` annualized on the equal-weight index;
the top-20 long-only book is `10.36%` / `0.39` Sharpe after the
benchmark-equivalent drag, versus `10.66%` / `0.71` for adjusted equal-weight.
The strategy still cannot hold unpriceable names, so its excess is an upper
bound. Details are in `data/demo/delisting.md`.

The future-link beta is in `data/demo/future_link.md`. Its formation model
beats an Adamic-Adar baseline (AUC 0.59 vs 0.51, precision@E 7.6% vs 1.8%),
while the retention model does **not** beat simply ranking current edge
strength (AUC 0.68 vs 0.70). The forecast graph goes from 196 to 200 edges
(91 kept, 109 new, 105 dropped) and is a topology forecast, not a buy list.

The diffusion beta is in `data/demo/diffusion.md`. It propagates the 20 largest
cross-sectional shock days in the trailing window across the reverse lead-lag
graph and summarizes each stock's 20-scenario return distribution into a
confidence score (direct/diffused SNR correlation `+0.66`).

The first joint head ablation is in `data/demo/head_ablation.md`; the chart is
`.local/heads_ablation.png`. Over 41 monthly out-of-sample folds, future link
is the best single return head (IC `+0.014`, long-short Sharpe `0.71`) but does
not clear significance. Resilience is a risk head (volatility IC `-0.137`,
drawdown IC `-0.095`), diffusion is a downside head (downside spread `+5.12%`),
and the method-map `0.5 × resilience` return weight is not supported — dropping
resilience improves the ensemble's long-short Sharpe from `0.18` to `0.94`.

![dashboard](docs/dashboard.png)

---

<a href="https://chatbot.ai-sdk.dev/demo">
  <img alt="Chatbot" src="app/(chat)/opengraph-image.png">
  <h1 align="center">Chatbot</h1>
</a>

<p align="center">
    Chatbot (formerly AI Chatbot) is a free, open-source template built with Next.js and the AI SDK that helps you quickly build powerful chatbot applications.
</p>

<p align="center">
  <a href="https://chatbot.ai-sdk.dev/docs"><strong>Read Docs</strong></a> ·
  <a href="#features"><strong>Features</strong></a> ·
  <a href="#model-providers"><strong>Model Providers</strong></a> ·
  <a href="#deploy-your-own"><strong>Deploy Your Own</strong></a> ·
  <a href="#running-locally"><strong>Running locally</strong></a>
</p>
<br/>

## Features

- [Next.js](https://nextjs.org) App Router
  - Advanced routing for seamless navigation and performance
  - React Server Components (RSCs) and Server Actions for server-side rendering and increased performance
- [AI SDK](https://ai-sdk.dev/docs/introduction)
  - Unified API for generating text, structured objects, and tool calls with LLMs
  - Hooks for building dynamic chat and generative user interfaces
  - Supports OpenAI, Anthropic, Google, xAI, and other model providers via AI Gateway
- [shadcn/ui](https://ui.shadcn.com)
  - Styling with [Tailwind CSS](https://tailwindcss.com)
  - Component primitives from [Radix UI](https://radix-ui.com) for accessibility and flexibility
- Data Persistence
  - [Neon Serverless Postgres](https://vercel.com/marketplace/neon) for saving chat history and user data
  - [Vercel Blob](https://vercel.com/storage/blob) for efficient file storage
- [Auth.js](https://authjs.dev)
  - Simple and secure authentication

## Model Providers

This template uses the [Vercel AI Gateway](https://vercel.com/docs/ai-gateway) to access multiple AI models through a unified interface. Models are configured in `lib/ai/models.ts` with per-model provider routing. Included models: Mistral, Moonshot, DeepSeek, OpenAI, and xAI.

### AI Gateway Authentication

**For Vercel deployments**: Authentication is handled automatically via OIDC tokens.

**For non-Vercel deployments**: You need to provide an AI Gateway API key by setting the `AI_GATEWAY_API_KEY` environment variable in your `.env.local` file.

With the [AI SDK](https://ai-sdk.dev/docs/introduction), you can also switch to direct LLM providers like [OpenAI](https://openai.com), [Anthropic](https://anthropic.com), [Cohere](https://cohere.com/), and [many more](https://ai-sdk.dev/providers/ai-sdk-providers) with just a few lines of code.

## Deploy Your Own

You can deploy your own version of Chatbot to Vercel with one click:

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/templates/next.js/chatbot)

## Running locally

You will need to use the environment variables [defined in `.env.example`](.env.example) to run Chatbot. It's recommended you use [Vercel Environment Variables](https://vercel.com/docs/projects/environment-variables) for this, but a `.env` file is all that is necessary.

> Note: You should not commit your `.env` file or it will expose secrets that will allow others to control access to your various AI and authentication provider accounts.

1. Install Vercel CLI: `npm i -g vercel`
2. Link local instance with Vercel and GitHub accounts (creates `.vercel` directory): `vercel link`
3. Download your environment variables: `vercel env pull`

```bash
pnpm install
pnpm db:migrate # Setup database or apply latest database changes
pnpm dev
```

Your app template should now be running on [localhost:3000](http://localhost:3000).
