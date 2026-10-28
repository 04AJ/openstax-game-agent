// Snapdragon Litters: the game-builder's reference example.
// Every answer, chance outcome, and book quote comes from the game SDK (references/sdk.md);
// this file only renders levels from the design and records what the student does.

const $ = (id) => document.getElementById(id);
const LITTER_SIZE = 4;

let sdk, design, levelIndex = 0, attempts = 0;

async function main() {
  sdk = await GameSDK.start();
  design = await sdk.design();
  $("attribution").textContent = (await sdk.passage("fs-id1871522")).attribution;
  $("prediction").addEventListener("submit", (event) => {
    event.preventDefault();
    commit();
  });
  $("next").addEventListener("click", () => show(levelIndex + 1));
  show(0);
}

function level() {
  return design.levels[levelIndex];
}

async function show(index) {
  levelIndex = index;
  attempts = 0;
  for (const id of ["feedback", "litter"]) $(id).textContent = "";
  $("source").hidden = true;
  $("next").hidden = true;
  if (index >= design.levels.length) {
    $("task").textContent = "You finished every level.";
    $("prediction").hidden = true;
    return;
  }
  $("task").textContent = level().task;
  await renderChoices();
  $("prediction").hidden = false;
}

// A fresh cross after each wrong answer, cycling through the design's examples.
function currentInputs() {
  const examples = level().answer.examples;
  return examples[attempts % examples.length];
}

async function renderChoices() {
  const box = $("choices");
  box.textContent = "";
  if ("adapter" in level().answer) {
    // Offer every phenotype the gene can show, not just the ones this cross produces.
    const labels = new Set();
    for (const inputs of allExamples(level().answer.adapter)) {
      const { result } = await sdk.run(level().answer.adapter, inputs);
      Object.keys(result.phenotypes).forEach((label) => labels.add(label));
    }
    const inputs = currentInputs();
    box.append(legend(`${inputs.parent1} x ${inputs.parent2}: how many of each, as a ratio?`));
    for (const label of labels) box.append(numberField(label));
  } else {
    // Fact level: pick the statement the book supports; the fact's own claim is the answer key.
    const facts = await Promise.all(level().answer.facts.map((id) => sdk.fact(id)));
    const options = [facts[0].claim, "A haploid parasite needs two drug-resistant alleles to be resistant."];
    box.append(legend("Which statement does the textbook support?"));
    options.sort().forEach((text) => box.append(radioField(text)));
  }
}

async function commit() {
  attempts += 1;
  const lv = level();
  let correct, misconception = null, answer;
  if ("adapter" in lv.answer) {
    const inputs = currentInputs();
    answer = [...$("choices").querySelectorAll("input")]
      .filter((el) => Number(el.value) > 0)
      .map((el) => [el.name, Number(el.value)]);
    ({ correct } = await sdk.check(lv.answer.adapter, inputs, "phenotype_ratio", answer));
    if (!correct) misconception = await sdk.diagnose(lv.concept, inputs, "phenotypes", answer);
    // Graded before sampling: the litter only illustrates chance.
    sdk.log("prediction", { level: lv.id, concept: lv.concept, answer, correct, misconception: misconception?.misconception ?? null });
    const { samples } = await sdk.run(lv.answer.adapter, inputs, { samples: LITTER_SIZE });
    $("litter").textContent = `A litter of ${LITTER_SIZE}: ${samples.join(", ")}`;
    await cite("fs-id1871522");
  } else {
    const chosen = $("choices").querySelector("input:checked");
    answer = chosen ? chosen.value : null;
    const fact = await sdk.fact(lv.answer.facts[0]);
    correct = answer === fact.claim;
    sdk.log("prediction", { level: lv.id, concept: lv.concept, answer, correct, misconception: null });
    $("source").textContent = `“${fact.quote}” (${fact.passage})`;
    $("source").hidden = false;
  }
  feedback(correct, misconception);
}

function feedback(correct, misconception) {
  const lv = level();
  const box = $("feedback");
  box.className = correct ? "correct" : "wrong";
  if (correct) {
    box.textContent = "Correct.";
    sdk.log("level_complete", { level: lv.id, attempts });
    $("next").hidden = false;
  } else {
    box.textContent = misconception ? `${misconception.correction} ${lv.retry_feedback}` : lv.retry_feedback;
    renderChoices();
  }
}

async function cite(passageId) {
  const passage = await sdk.passage(passageId);
  $("source").textContent = `${passage.text} (${passage.id})`;
  $("source").hidden = false;
}

function allExamples(adapter) {
  return design.levels.filter((lv) => lv.answer.adapter === adapter).flatMap((lv) => lv.answer.examples);
}

function legend(text) {
  const el = document.createElement("legend");
  el.textContent = text;
  return el;
}

function numberField(name) {
  const label = document.createElement("label");
  const input = Object.assign(document.createElement("input"), { type: "number", min: "0", step: "1", value: "0", name });
  label.append(`${name} `, input);
  return label;
}

function radioField(text) {
  const label = document.createElement("label");
  const input = Object.assign(document.createElement("input"), { type: "radio", name: "statement", value: text });
  label.append(input, ` ${text}`);
  return label;
}

main();
