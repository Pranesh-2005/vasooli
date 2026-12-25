# Vasooli

An AI voice agent that follows up on unpaid invoices in the buyer's own language, and records only the promises it can prove.

**AI talks, code decides, owner approves.**

Status: early build for the Sarvam Year-End Hackathon. Nothing is usable yet.

## Planned

- Read an invoice with Sarvam Document AI; the owner confirms every field before a call.
- Talk to the buyer in the browser using Saaras, Sarvam 105B and Bulbul.
- Classify replies with Sarvam Prism, then validate amounts and dates in plain Python.
- Save a promise only after reading it back and hearing a clear yes, with audio and transcript as proof.

## Setup

Copy `.env.example` to `.env` and add your Sarvam API key. Run steps will follow with the first working call.
