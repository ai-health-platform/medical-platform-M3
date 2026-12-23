const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const source = fs.readFileSync("webapp/static/webapp/script.js","utf8");

function page(extra={}) {
    const elements = [];
    function element(tag) {
        const el = {tag,value:"",style:{},dataset:{},children:[],focus(){},scrollIntoView(){},
            append(child){this.children.push(child);},addEventListener(k,fn){this[k]=fn;},
            requestSubmit(){this.submit({preventDefault(){}});},
            querySelector(){return element();},querySelectorAll(){return [];}};
        elements.push(el);
        return el;
    }
    const input = element(), composer = element(), sent = [];
    const document = {getElementById:id => id==="message" ? input : element(),
        querySelector:s=>s===".composer"? composer : element(),querySelectorAll:()=>[],
        createElement:element,addEventListener:(_,fn)=>fn()};
    async function fetch(url,opts){
        // Lecture de l'historique (GET sans corps) : liste vide, rien d'envoyé.
        if (!opts || !opts.body) return {ok:true,status:200,json:async()=>({data:{conversations:[]}})};
        sent.push(JSON.parse(opts.body));
        return {ok:true,status:200,json:async()=>({type:"appointment",data:{missing_fields:["patient_name","contact"]},...extra})};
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

test("La conversation renvoyée par le serveur est reprise au message suivant",async()=>{
    const p=page({conversation_id:"c-fictive"});
    await p.submit("Bonjour");
    assert.deepEqual(p.sent[0],{message:"Bonjour"});
    await p.submit("Quels sont les symptômes de la grippe ?");
    assert.deepEqual(p.sent[1],{message:"Quels sont les symptômes de la grippe ?",conversation_id:"c-fictive"});
});

test("Le formulaire de rendez-vous envoie les champs saisis sans les extraire du texte",async()=>{
    const p=page();
    const original="Je voudrais un rendez-vous en cardiologie.";
    await p.submit(original);
    const form=p.elements.find(e=>e.className==="appointment-form");
    assert.ok(form, "formulaire affiché pour les informations manquantes");
    const control=name=>p.elements.find(e=>e.name===name && e.className!=="appointment-form");
    control("patient_name").value="Sara Test";
    control("contact").value="sara@example.invalid";
    form.onsubmit({preventDefault(){}});
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(p.sent.length,2);
    assert.deepEqual(p.sent[1],{message:original,parameters:{patient_name:"Sara Test",contact:"sara@example.invalid"}});
    assert.ok(control("patient_name").disabled, "champs verrouillés après l'envoi");
});

test("Entrée envoie le message, Maj+Entrée et la saisie composée n'envoient rien",async()=>{
    const p=page();
    const key=(opts)=>{let prevented=false;
        p.input.keydown({key:"Enter",shiftKey:false,isComposing:false,keyCode:13,...opts,preventDefault(){prevented=true;}});
        return prevented;};
    p.input.value="Bonjour";
    assert.equal(key({shiftKey:true}),false,"Maj+Entrée garde le retour à la ligne");
    assert.equal(key({isComposing:true}),false,"saisie composée non interrompue");
    assert.equal(key({key:"a"}),false);
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(p.sent.length,0);
    assert.equal(key({}),true,"Entrée seule n'insère pas de ligne");
    await new Promise(resolve=>setImmediate(resolve));
    assert.deepEqual(p.sent,[{message:"Bonjour"}]);
    assert.equal(p.input.value,"","champ vidé après l'envoi");
});

test("Une réponse générale en Markdown est mise en forme, comme du texte uniquement",async()=>{
    const answer="**La fièvre (ou hyperthermie) :** C'est une élévation de la température.\n\n"+
        "### Ce qui peut provoquer la fièvre\n- **Infections** : virales.\n- Inflammations.\n\n"+
        "1. Mesurer\n2. Consulter\n\nAttention <img src=x onerror=alert(1)>";
    const p=page({type:"answer",data:{answer,sources:[]}});
    await p.submit("c'est quoi la fièvre");
    const text=el=>typeof el==="string"?el:(el.textContent||"")+el.children.map(text).join("");
    const of=tag=>p.elements.filter(e=>e.tag===tag);
    assert.deepEqual(of("strong").map(text),["La fièvre (ou hyperthermie) :","Infections"]);
    const heading=of("p").find(e=>e.className==="answer-heading");
    assert.equal(text(heading),"Ce qui peut provoquer la fièvre");
    assert.equal(of("ul").length,1);
    assert.equal(of("ol").length,1);
    assert.deepEqual(of("li").map(text),["Infections : virales.","Inflammations.","Mesurer","Consulter"]);
    const all=p.elements.map(text).join(" ");
    assert.ok(!/\*\*|###/.test(all),"plus de symboles Markdown");
    assert.ok(all.includes("<img src=x onerror=alert(1)>"),"le HTML reste du texte");
    assert.ok(!p.elements.some(e=>"innerHTML" in e),"aucun innerHTML");
});

test("Un tableau Markdown devient un vrai tableau, sans barres ni ligne de séparation",async()=>{
    const answer="Les plus courants sont :\n\n| Symptôme | Description |\n|---------|:-----------|\n"+
        "| **Fièvre élevée** | Souvent entre 38 °C et 40 °C. |\n| Toux sèche | Peut devenir productive.<br>Parfois longue. |\n\nConsultez si besoin.";
    const p=page({type:"answer",data:{answer,sources:[]}});
    await p.submit("Quels sont les symptômes de la grippe ?");
    const text=el=>typeof el==="string"?el:(el.textContent||"")+el.children.map(text).join("");
    const of=tag=>p.elements.filter(e=>e.tag===tag);
    assert.equal(of("table").length,1);
    assert.deepEqual(of("th").map(text),["Symptôme","Description"]);
    assert.deepEqual(of("td").map(text),["Fièvre élevée","Souvent entre 38 °C et 40 °C.","Toux sèche","Peut devenir productive. Parfois longue."]);
    assert.deepEqual(of("strong").map(text),["Fièvre élevée"]);
    assert.equal(of("tr").length,3,"la ligne |---| n'est pas affichée");
    const all=p.elements.map(text).join(" ");
    assert.ok(!all.includes("|"),"plus de barres verticales");
    assert.ok(all.includes("Consultez si besoin."));
});
