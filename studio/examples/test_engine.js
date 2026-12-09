const MDR = require('../assets/engine.js');

const tests = [
  ['print("مرحبا")', 'مرحبا'],
  ['let س = 5\nprint(س + 3)', '8'],
  ['fn جمع(ا, ب) { return ا + ب }\nprint(جمع(2,3))', '5'],
  ['let س = 0\nwhile س < 3 { print(س) س = س + 1 }', '0\n1\n2'],
  ['if 5 > 3 { print("نعم") } else { print("لا") }', 'نعم'],
  ['let ق = [1,2,3]\npush(ق, 4)\nprint(len(ق))', '4'],
  ['print(7 / 2)', '3'],
  ['print(7.0 / 2)', '3.5'],
  ['print("أ" + "ب")', 'أب'],
  ['let x = 10\nprint(x * 2 - 5)', '15'],
];

let pass = 0, fail = 0;
for (const [src, want] of tests) {
  const r = MDR.run(src);
  const got = r.ok ? r.out : 'ERR: ' + r.err;
  if (got === want) { pass++; }
  else { fail++; console.log('❌', JSON.stringify(src), '\n  want:', JSON.stringify(want), '\n  got :', JSON.stringify(got)); }
}
console.log(`\n${pass} نجح، ${fail} فشل`);
process.exit(fail ? 1 : 0);
