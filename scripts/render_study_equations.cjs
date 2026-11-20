"use strict";

// Run with bundled Node/sharp and MathJax from the isolated document tool folder.
const fs = require("fs");
const path = require("path");
const sharp = require("sharp");
const { mathjax } = require("mathjax-full/js/mathjax.js");
const { TeX } = require("mathjax-full/js/input/tex.js");
const { SVG } = require("mathjax-full/js/output/svg.js");
const { liteAdaptor } = require("mathjax-full/js/adaptors/liteAdaptor.js");
const { RegisterHTMLHandler } = require("mathjax-full/js/handlers/html.js");
const { AllPackages } = require("mathjax-full/js/input/tex/AllPackages.js");

const adaptor = liteAdaptor();
RegisterHTMLHandler(adaptor);
const document = mathjax.document("", { InputJax: new TeX({ packages: AllPackages }), OutputJax: new SVG({ fontCache: "local" }) });
const formulas = [
  String.raw`a_{jk}=q_jb_{jk},\qquad j\in J,\ k\in K.`,
  String.raw`\sum_{\ell\in L_k}x_{\sigma(s),\ell}=a_{\sigma(s),k},\qquad k\in K,`,
  String.raw`0\leq x_{\sigma(s),\ell}\leq B_\ell^{(s-1)},\qquad\ell\in L_k.`,
  String.raw`B_\ell^{(s)}=B_\ell^{(s-1)}-x_{\sigma(s),\ell}.`,
  String.raw`r_j=\max\{\tau_\ell:x_{j\ell}>0\}.`,
  String.raw`S_{i,1}=\max(C_{i-1,1},r_{\pi(i)}),`,
  String.raw`S_{i,u}=\max(C_{i-1,u},C_{i,u-1}),\qquad u=2,\ldots,m,`,
  String.raw`C_{i,u}=S_{i,u}+p_{\pi(i),u}.`,
  String.raw`T_j(\pi)=\max(0,C_j(\pi)-d_j).`,
  String.raw`\mathrm{STO}(\pi)=\sum_{j\in J_A}T_j(\pi).`,
  String.raw`K_j(\pi)=k_j\max(0,C_j(\pi)-d_j-g_j),`,
  String.raw`K(\pi)=\sum_{j\in J_A}K_j(\pi).`,
  String.raw`N_i=N_{i-1},\qquad R_i=R_{i-1}-A_{\pi(i)}.`,
  String.raw`N_i=N_{i-1}+1,\qquad R_i=100-A_{\pi(i)}.`,
  String.raw`W(\pi)=100N_h-\sum_{j\in J_A}A_j.`,
  String.raw`\mathrm{STO}^{*}=\min_{\pi\in\Pi(J_A)}\mathrm{STO}(\pi),`,
  String.raw`\Pi_\varepsilon=\{\pi\in\Pi(J_A):\mathrm{STO}(\pi)\leq\mathrm{STO}^{*}+\varepsilon\}.`,
  String.raw`\pi_\varepsilon\in\mathop{\mathrm{arg\,min}}_{\pi\in\Pi_\varepsilon}W(\pi).`,
  String.raw`t=\max(v_1,\min_{j\in U}r_j),\qquad U(t)=\{j\in U:r_j\leq t\}.`,
  String.raw`\mathrm{STO}=0+(70-60)+0+(180-110)=80\ \mathrm{min}.`,
  String.raw`\mathrm{STO}_{\mathrm{EDD}}=0+(34-15)+(37-20)=36\ \mathrm{min}.`,
  String.raw`\mathrm{STO}_{\mathrm{CR}}=0+0+(34-15)=19\ \mathrm{min}.`,
  String.raw`\mathrm{STO}=0+(26-14)+(29-10)=31\ \mathrm{min}.`,
  String.raw`K=10\cdot(180-110-10)=600\ \mathrm{j.p.}`,
  String.raw`\mathrm{STO}=0+10+0+120=130\ \mathrm{min},`,
  String.raw`K=1\cdot(180-60-10)=110\ \mathrm{j.p.}`,
  String.raw`K=1\cdot(80-60-10)+10\cdot(180-110-10)=610\ \mathrm{j.p.}`,
];

function svgFragment(latex) {
  const html = adaptor.outerHTML(document.convert(latex, { display: true }));
  if (html.includes('data-mml-node="merror"')) throw new Error(`Invalid formula: ${latex}`);
  const svg = html.slice(html.indexOf("<svg"), html.indexOf("</svg>")+6);
  const viewBox = /viewBox="([^"]+)"/.exec(svg)[1];
  const [, , width, height] = viewBox.split(/\s+/).map(Number);
  return { viewBox, width, height, content: svg.slice(svg.indexOf(">")+1,svg.lastIndexOf("</svg>")) };
}

async function main() {
  const root = path.resolve(__dirname, "../output/two-stage");
  const output = path.join(root,"figures/equations");
  fs.mkdirSync(output,{recursive:true});
  const widthInches = Number(process.argv[2] || 6.5);
  const width = widthInches*96;
  const scale = 16/1000; // 12 pt at 96 CSS pixels per inch.
  const entries = [];
  for (let i=0;i<formulas.length;i++) {
    const formula=svgFragment(formulas[i]), number=svgFragment(`(${i+1})`);
    const fw=formula.width*scale, fh=formula.height*scale;
    const nw=number.width*scale, nh=number.height*scale;
    if (fw>width-2*nw-24) throw new Error(`Equation ${i+1} exceeds its column`);
    const height=Math.max(fh,nh)+12;
    const inner=(f,x)=>`<svg x="${x}" y="${(height-f.height*scale)/2}" width="${f.width*scale}" height="${f.height*scale}" viewBox="${f.viewBox}">${f.content}</svg>`;
    const svg=`<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"><rect width="100%" height="100%" fill="white"/>${inner(formula,(width-fw)/2)}${inner(number,width-nw-1)}</svg>`;
    const name=`equation-${String(i+1).padStart(2,"0")}`;
    fs.writeFileSync(path.join(output,name+".svg"),svg);
    await sharp(Buffer.from(svg.replace(/currentColor/g,"#000000")),{density:360}).flatten({background:"#ffffff"}).removeAlpha().png().toFile(path.join(output,name+".png"));
    entries.push({number:i+1,latex:formulas[i],width_inches:widthInches,height_inches:height/96});
  }
  fs.writeFileSync(path.join(output,"manifest.json"),JSON.stringify(entries,null,2));
  process.stdout.write(`MATHJAX_EQUATIONS_OK count=${entries.length} column_inches=${widthInches}\n`);
}
main().catch(error=>{process.stderr.write(error.stack+"\n");process.exit(1);});
