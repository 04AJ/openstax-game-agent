import type { GameView } from "../types";
import { Genotype } from "./Alleles";
import Critter from "./Critter";
import { AiAvatar } from "./OpponentFeed";

interface Props {
  view: GameView;
  busy: boolean;
  act: (action: Record<string, unknown>) => void;
}

const SEX = { female: "♀", male: "♂" } as const;

export function TradeOffer({ view, busy, act }: Props) {
  const offer = view.pending_trade;
  if (!offer) return null;
  const pitch = [...view.events].reverse().find((e) => e.kind === "trade_offer")?.data.text as string | undefined;
  const gene = view.genes[offer.gene];
  return (
    <section className="panel trade">
      <div className="trade-head">
        <AiAvatar size={44} />
        <div className="bubble ai">
          <span className="bubble-tag">🤝 Trade offer · free to answer</span>
          <p>{pitch ?? `Want a ${offer.phenotype} colony for ${offer.price} supplies?`}</p>
        </div>
      </div>
      <div className="trade-body">
        <div className="critter-stage">
          <Critter phenotype={offer.phenotype} size={92} highlight />
        </div>
        <div>
          <strong>
            {offer.sex ? `${SEX[offer.sex]} ` : ""}
            {offer.phenotype}
          </strong>
          <span className="muted">
            {gene.name} · genotype unknown · 🪙 {offer.price}
          </span>
          <p className="muted small-text">Think it over: what alleles could it be hiding?</p>
          <div className="chip-row">
            <button disabled={busy || view.supplies.student < offer.price} onClick={() => act({ type: "trade", accept: true })}>
              Accept · 🪙 {offer.price}
            </button>
            <button className="ghost" disabled={busy} onClick={() => act({ type: "trade", accept: false })}>
              Decline
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}

export default function Actions({ view, busy, act }: Props) {
  const cost = Number(view.rules.recruit_cost);
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Other moves</h2>
        <span className="muted">Each move uses your turn</span>
      </div>
      <h3 className="sub">Recruit a certified breeder · 🪙 {cost}</h3>
      <p className="muted small-text">These animals come with a known genotype, which makes them reliable parents.</p>
      <ul className="pool-grid">
        {view.pool.map((p) => {
          const gene = view.genes[p.gene];
          return (
            <li key={p.index}>
              <button className="pool-card" disabled={busy || view.supplies.student < cost} onClick={() => act({ type: "recruit", pool_index: p.index })}>
                <Critter phenotype={p.phenotype} size={64} highlight />
                <span className="colony-phenotype">
                  {p.genotype.endsWith("/Y") ? "♂ " : gene.x_linked ? "♀ " : ""}
                  {p.phenotype}
                </span>
                <Genotype gene={gene} genotype={p.genotype} size="sm" />
                <span className="muted small-text">{gene.name}</span>
              </button>
            </li>
          );
        })}
      </ul>
      <button className="ghost wide" disabled={busy} onClick={() => act({ type: "pass" })}>
        ⏭ Pass this round
      </button>
    </section>
  );
}
