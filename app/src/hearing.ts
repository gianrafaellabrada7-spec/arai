/** Fifty things to say, for checking how well ARAI hears one person on one microphone. */
export const PHRASES = [
  "Open my notes about the traffic light.",
  "What is the difference between a diode and a transistor?",
  "Remind me what we decided yesterday.",
  "Create a folder called lab reports.",
  "How many ohms is a brown, black, red resistor?",
  "Summarize this document in three sentences.",
  "What time is it in London right now?",
  "Explain Ohm's law like I'm a beginner.",
  "Search the web for the latest space news.",
  "Which pin on the board controls the servo?",
  "Read the first page of my thesis.",
  "My code throws an index error on line forty two.",
  "Convert twelve volts to five volts safely.",
  "What should I study first for the exam?",
  "Make the introduction shorter and clearer.",
  "How do I calibrate the temperature sensor?",
  "Write a function that sorts an array.",
  "The camera isn't detecting anything at night.",
  "Compare these two motors for me.",
  "Can you check my math on this problem?",
  "Paki-explain nga yung Fourier transform.",
  "Ano ang ibig sabihin ng error na ito?",
  "Can you check kung tama yung code ko?",
  "Gumawa ka ng folder para sa thesis ko.",
  "Kailan ba yung deadline ng project natin?",
  "I-summarize mo nga itong article.",
  "Hindi ko maintindihan yung second step.",
  "Paano ko ba aayusin yung wiring nito?",
  "Mas okay ba kung gagamit ako ng relay?",
  "Sige, ituloy natin bukas ng umaga.",
  "Ano ang mas mura, yung sensor o yung module?",
  "Bakit hindi gumagana yung LED ko?",
  "Hanapin mo yung notes ko tungkol sa circuits.",
  "Pwede bang mas simple yung explanation?",
  "Nasaan na yung file na ginawa natin kahapon?",
  "Anong oras magsisimula yung klase ko?",
  "Isulat mo ito sa notes ko, please.",
  "Tama ba itong computation ko sa voltage?",
  "Kumusta ang panahon ngayong gabi?",
  "Salamat, okay na ako dito.",
  "Let's test the prototype bago mag Friday.",
  "The report is due na, so tulungan mo ako.",
  "Gusto ko ng example na may actual numbers.",
  "I think may mali sa third equation.",
  "Ilagay mo sa table yung results.",
  "What if palitan natin yung battery?",
  "Can we see Saturn tonight?",
  "Anong magandang title para sa research namin?",
  "Stop muna, may tatawag sa akin.",
  "That's all for now, thank you.",
];

export function words(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/[’']/g, "")
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim()
    .split(" ")
    .filter(Boolean);
}

/** How many words were missed, added or changed between what was said and what was heard. */
export function wordMistakes(said: string, heard: string): number {
  const from = words(said);
  const to = words(heard);
  let row = to.map((_, i) => i + 1);
  row.unshift(0);
  from.forEach((word, i) => {
    const next = [i + 1];
    to.forEach((other, j) => {
      next.push(Math.min(row[j + 1]! + 1, next[j]! + 1, row[j]! + (word === other ? 0 : 1)));
    });
    row = next;
  });
  return row[to.length]!;
}
