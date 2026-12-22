# Stock Visualizer

![GitHub](https://img.shields.io/badge/github-%23121011.svg?style=for-the-badge&logo=github&logoColor=white)![Python](https://img.shields.io/badge/python-%233670A0.svg?style=for-the-badge&logo=python&logoColor=ffdd54)![FastAPI](https://img.shields.io/badge/fastapi-%23009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)![React](https://img.shields.io/badge/react-%2320232a.svg?style=for-the-badge&logo=react&logoColor=%2361DAFB)![Vite](https://img.shields.io/badge/vite-%23646CFF.svg?style=for-the-badge&logo=vite&logoColor=white)![NPM](https://img.shields.io/badge/npm-CB3837?style=for-the-badge&logo=npm&logoColor=white)

WebSocket based live stocks dashboard. Supports several symbols and 7 candle intervals, including 1 second candles. Built with FastAPI, Python, and React. Leverages Alpaca for live stock data and TradingView for sleek candle charts. Manages trade bucketing based on intervals, handles empty candles, overcomes network jitters and lag, and allows concurrent charts.

![Dashboard Demo](./docs/demo.gif)

## Overview

The Stock Visualizer allows users to view multiple live stock charts at once. The ability to switch symbol and candle interval is seamless.

Live data is streamed from Alpaca (https://alpaca.markets/). It is then bucketed into intervals, transformed into candle data, and cached. Candles are broadcast to the frontend based on subscriptions. Each subscription is a combination of symbol and interval and corresponds 1-to-1 to a chart.

Each chart is built using TradingView (https://www.tradingview.com/). They provide sleek, customizable charts with timestamps, current price indicators, color-coded candles, and intuitive panning and zooming.

### Symbols

Supports 8 symbols:

- AAPL (Apple)
- MSFT (Microsoft)
- GOOG (Google)
- AMZN (Amazon)
- NVDA (NVIDIA)
- META (Meta)
- TSLA (Tesla)
- SPY (S&P 500 ETF Trust)

### Intervals

The architecture supports any number of intervals spanning any amount of time; these are the 7 I've chosen for short-term trading.

- 1 second
- 5 second
- 15 second
- 1 minute
- 5 minute
- 15 minute
- 1 hour

### Indicators

Each chart has its own toggles. Values are calculated on the server and sent with every candle.

| Indicator | Settings | Shown as |
|---|---|---|
| VWAP and bands | From 9:30 ET, 1 and 2 standard deviations | Lines over price |
| EMA | 9 and 20 candles | Lines over price |
| Opening range | High and low of 9:30-9:45 ET | Lines over price |
| Volume | | Bars below price |
| RSI | 14 candles | Own pane |
| MACD | 12/26/9 | Own pane |
| ATR | 14 candles | Number |
| RVOL | Last closed candle against the 20 before it | Number |

Good to know:

- Alpaca's free feed only has trades from the **IEX** exchange, a small part of the whole market. VWAP and volume will therefore differ from platforms that use the full feed.
- Candles without trades leave the indicators unchanged.
- Early market closes (1pm ET, a few days a year) are not handled. VWAP keeps running until 4pm on those days.
- Periods are set in `server/config.py`. If you change one, update its label in `client/src/indicators/definitions.js`.

## Features

- Live market data
- Technical indicators for day trading
- Current price per chart, with the percentage change since today's open
- Per symbol per interval WebSocket subscriptions
- Any number of charts
- History loaded at startup: 15 days for intervals of 1 minute and up, today's trades for 5s and 15s, and the last hour for 1s
- Handles network jitters
- Gracefully displays empty candles
- Backend WebSocket subscription map with clean disconnects/unsubscribes
- Backend logging

## Architecture

```mermaid
flowchart TD
    alpaca["Alpaca live trades"]

    subgraph server["Server (FastAPI)"]
        ingest["Ingest"]
        backfill["Backfill<br/>once, at startup"]
        queue[("Tick queue")]
        consumer["Candle consumer"]
        heartbeat["Heartbeat clock"]
        engine["Candle engine<br/>current candles + history + indicators<br/>per symbol and interval"]
        handler["WebSocket handler"]
        manager["Connection manager<br/>subscriptions"]
    end

    subgraph client["Client (React)"]
        context["WebSocket context"]
        charts["Price charts<br/>one symbol + interval each"]
    end

    alpaca -->|trades| ingest
    alpaca -->|past bars and trades| backfill
    backfill --> engine
    ingest -->|ticks| queue
    queue --> consumer
    consumer -->|update candles| engine
    heartbeat -->|close candles on time| engine
    engine -->|candle events| manager
    engine -->|history| handler
    handler -->|add / remove subscriptions| manager
    manager -->|live candles| context
    handler -->|history snapshot| context
    context -->|subscribe / unsubscribe| handler
    context <--> charts
```

0. **Backfill:** at startup, recent bars and trades are loaded into the candle engine. Live ticks wait in the queue until this is done.
1. **Ingest:** trades stream in from Alpaca and are placed on a queue as ticks.
2. **Build candles:** the consumer passes each tick to the candle engine, which updates the current candle for every interval of that symbol. A heartbeat closes candles on time, even when there are no trades.
3. **Subscribe:** each chart subscribes to a symbol and interval, and receives the cached history as a snapshot.
4. **Broadcast:** live candle updates are sent to every client subscribed to that symbol and interval.

## Tech Stack

### Backend

- Python 3.10.0
- FastAPI
- asyncio
- pip
- alpaca-py
- logging

### Frontend

- JavaScript
- React
- Vite
- WebSockets
- TradingView
- NPM

## Development

Run the server without live market data, for example after hours. Prices are then simulated:

```
DATA_SOURCE=random        # in server/.env, default is alpaca
```

Run the server tests from `server/`:

```
python -m unittest discover -s tests -t .
```

## Motivation

Stocks, trading, and economics in general have always been interesting to me. Smart investing is a great way to build wealth and become financially secure, and the market has an unimaginable amount of data. That combination makes it a topic worth exploring.

This project provided me with an opportunity to work through the fun challenge of combining live candle updates and candle closures across multiple different intervals while also managing incoming market data.

I want to add AI elements to analyze each chart with technical indicators, market context and sentiment, and provide entry and exit points.

## Project Structure

```
stock_visualizer/
├── server/
│   ├── engine/
│   ├── indicators/
│   ├── models/
│   ├── services/
│   ├── tests/
│   ├── utils/
│   ├── websocket/
│   ├── alpaca_test.py (exploring functionality and data structure)
│   ├── config.py
│   ├── main.py
│   └── requirements.txt
│
├── client/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   │   ├── ChartCard.jsx
│   │   │   ├── Dashboard.css
│   │   │   ├── Dashboard.jsx
│   │   │   ├── IndicatorLegend.jsx
│   │   │   ├── IndicatorMenu.jsx
│   │   │   ├── Indicators.css
│   │   │   ├── Intervals.css
│   │   │   ├── Intervals.jsx
│   │   │   ├── PriceChart.jsx
│   │   │   ├── Quote.css
│   │   │   ├── Quote.jsx
│   │   │   ├── Symbols.css
│   │   │   └── Symbols.jsx
│   │   ├── hooks/
│   │   ├── indicators/
│   │   ├── services/
│   │   ├── App.css
│   │   ├── App.jsx
│   │   ├── config.js
│   │   ├── index.css
│   │   └── main.jsx
│   ├── index.html
│   ├── package.json
│   ├── eslint.config.js
│   └── vite.config.js
│
├── docs/
│   └── demo.gif
│
└── README.md
```

## Future Improvements

- Implement Redis cache for persistence
- Daily candles for long-term trading
- tracemalloc for memory optimization
- Agentic capabilities for technical indicators, market sentiment, etc.
