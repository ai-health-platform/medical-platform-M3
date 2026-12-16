const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const source = fs.readFileSync("webapp/static/webapp/script.js","utf8");

function page() {
    const elements = [];
    function element() {
        const el = {value:"",style:{},dataset:{},children:[],focus(){},scrollIntoView(){},
            append(child){this.children.push(child);},addEventListener(k,fn){this[k]=fn;},
            querySelector(){return element();},querySelectorAll(){return [];}};
        elements.push(el);
        return el;
    }
    const input = element(), composer = element(), sent = [];
    const document = {getElementById:id => id==="message" ? input : element(),
        querySelector:s=>s===".composer"? composer : element(),querySelectorAll:()=>[],
        createElement:element,addEventListener:(_,fn)=>fn()};
    async function fetch(url,opts){
        sent.push(JSON.parse(opts.body));
        return {json:async()=>({type:"appointment",data:{missing_fields:["patient_name","contact"]}})};
    }
    vm.runInNewContext(source,{document,fetch,setTimeout,clearTimeout,AbortController});
    async function submit(s){
        input.value=s;
        composer.submit({preventDefault(){}});
        await new Promise(resolve=>setImmediate(resolve));
    }
    return {submit,input,sent,elements};
}

test("Complément visible avant toute réservation et sans envoi implicite",async()=>{
    const p=page();
    const original="Je voudrais un rendez-vous en cardiologie demain matin.";
    const details="Au nom de Sara Test, contact sara@example.com à 13h00.";
    await p.submit(original);
    await p.submit(details);
    assert.equal(p.sent.length,1);
    assert.ok(p.input.value.includes(original));
    assert.ok(p.input.value.includes(details));
    await p.submit(p.input.value);
    assert.equal(p.sent.length,2);
    assert.ok(p.sent[1].message.includes(details));
});

test("Une nouvelle demande ne reprend pas les coordonnées précédentes",async()=>{
    const p=page();
    await p.submit("Je souhaite un rendez-vous en cardiologie.");
    for(const text of ["Je tousse depuis 3 jours", "Annuler mon rendez-vous", "Bonjour"]){
        await p.submit(text);
        assert.deepEqual(p.sent.at(-1),{message:text});
    }
});
