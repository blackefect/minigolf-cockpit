import re
"""Echter Browser gegen eine frische Umgebung (siehe README): Einrichtung, Konto, Rechte; dazu jede Seite hell, dunkel und am Handy
mit Bildschirmfoto nach /out und Prüfung auf Überbreite und Kontrast (mindestens 4,5:1)."""
import os
from playwright.sync_api import sync_playwright, expect
URL,CODE,ENG=os.environ["URL"],os.environ["CODE"],os.environ["ENG"]; PW="ein-gutes-passwort"
JS="""() => { const lum=c=>{const v=c.map(x=>{x/=255;return x<=.03928?x/12.92:((x+.055)/1.055)**2.4});return .2126*v[0]+.7152*v[1]+.0722*v[2]};
 const cv=document.createElement('canvas').getContext('2d',{willReadFrequently:true}); const rgb=s=>{cv.clearRect(0,0,1,1);cv.fillStyle=s;cv.fillRect(0,0,1,1);const d=cv.getImageData(0,0,1,1).data;return [...d]};
 const bad=[]; for(const e of document.querySelectorAll('body *')){ if(![...e.childNodes].some(n=>n.nodeType==3&&n.textContent.trim())||!e.checkVisibility()||e.closest('.hide,.map,:disabled+span,button:disabled'))continue;
 let b=e,bg; while(b){bg=rgb(getComputedStyle(b).backgroundColor); if(bg[3]>250)break; b=b.parentElement} if(!b)continue; const f=rgb(getComputedStyle(e).color); const a=lum(f.slice(0,3)),c=lum(bg.slice(0,3)); const r=(Math.max(a,c)+.05)/(Math.min(a,c)+.05); if(r<4.5)bad.push(e.textContent.trim().slice(0,30)+' '+r.toFixed(2)) }
 return {bad, wide: document.documentElement.scrollWidth-innerWidth} }"""
with sync_playwright() as p:
    br=getattr(p,ENG).launch(); errs=[]; found=[]
    def ctx(w=1280,h=860,dark=False):
        c=br.new_context(viewport={"width":w,"height":h},locale="de-DE",color_scheme="dark" if dark else "light"); g=c.new_page(); g.set_default_timeout(8000)
        g.on("console",lambda m:m.type=="error" and errs.append(m.text+" "+m.location.get("url","")+" auf "+g.url))
        go=g.goto; g.goto=lambda u: (g.wait_for_load_state(), go(u))[1]       # erst fertig laden: Ein abgebrochenes Laden meldet WebKit als Fehler
        return c,g
    c,g=ctx(); g.goto(f"{URL}/einrichten?code={CODE}"); g.screenshot(path=f"/out/{ENG}-setup.png")
    for k,v in dict(name="Ada Admin",username="ada",password=PW,repeat=PW).items(): g.fill(f"[name={k}]",v)
    g.click("main button"); expect(g.locator("h1")).to_have_text("Übersicht")
    g.click("nav >> text=/^Verwaltung/"); g.click("text=Konto anlegen"); g.fill("[name=name]","Bob Beispiel"); g.fill("[name=username]","bob"); start=g.input_value("[name=password]"); g.check("text=Mitglieder"); g.click("button:has-text('Konto anlegen')")
    expect(g.locator(".note.ok")).to_contain_text("angelegt")
    c2,b=ctx(); b.goto(URL); b.fill("[name=ident]","bob"); b.fill("[name=password]",start); b.click("main button"); expect(b.locator(".note.warn")).to_be_visible()
    b.fill("[name=current]",start); b.fill("[name=password]",PW); b.fill("[name=repeat]",PW); b.click("main button"); expect(b.locator("h1")).to_have_text("Übersicht")
    b.click(".modules a >> text=Pistenpläne"); expect(b.locator("h1")).to_have_text("Pistenpläne"); b.go_back(); expect(b.locator("h1")).to_have_text("Übersicht"); expect(b.locator("text=Verwaltung")).to_have_count(0)
    g.click(".tabs >> text=Gruppen"); g.click("text=Gruppe anlegen"); g.fill("[name=name]","Vorstand"); g.select_option("[name=role_benutzer]",label="Lesen – Nur ansehen"); g.check("text=Bob Beispiel"); g.click("text=Gruppe speichern")
    b.reload(); expect(b.locator("text=Verwaltung")).to_be_visible()
    g.click("text=Vorstand >> nth=-1"); g.click("summary"); expect(g.locator("button:has-text('Endgültig')")).to_be_visible()
    # Anlage anlegen, mit einem Pistenplan verknüpfen, mit Mausziehen zeichnen, speichern, ansehen
    g.goto(URL+"/pistenplaene/"); g.click("text=Pistenplan anlegen"); g.click("text=Anlage anlegen"); g.fill("[name=name]","Godesberg"); g.fill("[name=place]","Bonn"); g.fill("[name=website]","www.example.org"); g.fill("[name=notes]","Täglich ab 11 Uhr"); g.click("button:has-text('Anlage anlegen')"); expect(g.locator("h1")).to_have_text("Godesberg")
    g.click("text=Pistenplan anlegen"); expect(g.locator("[name=venue] option:checked")).to_have_text("Godesberg, Bonn"); g.click("button:has-text('Pistenplan anlegen')"); expect(g.locator(".tiles li")).to_have_count(18)
    g.click("text=Bahn 1 >> nth=0"); g.click("text=Plan bearbeiten"); area=g.locator(".stage svg.plan")
    def drag(q,*pts):
        q.locator(".stage svg.plan").scroll_into_view_if_needed(); r=q.locator(".stage svg.plan").bounding_box(); v=[float(x) for x in q.locator(".stage svg.plan").get_attribute("viewBox").split()]
        xy=[(r["x"]+(x-v[0])/v[2]*r["width"],r["y"]+(y-v[1])/v[3]*r["height"]) for x,y in pts]
        q.mouse.move(*xy[0]); q.mouse.down(); [q.mouse.move(*p,steps=5) for p in xy[1:]]; q.mouse.up()
    runs=lambda q: q.evaluate("JSON.parse(document.querySelector('[name=runs]').value)")
    expect(area.locator("image")).to_have_attribute("href",re.compile("beton/01.svg")); T,L=[43.6,112.2],[879.6,112.2]                         # Grafik der Bahn ist gleich da
    g.click("text=+ Neuer Lauf"); expect(area.locator("[data-point]")).to_have_count(2); p=runs(g)[0]["p"]; assert p==[T+[1],L+[1]],p
    drag(g,(250,112),(250,80)); p=runs(g)[0]["p"]; assert len(p)==3 and p[1][2]==1 and abs(p[1][0]-250)<4 and abs(p[1][1]-80)<4,p                 # auf die Linie: Punkt setzen und ziehen
    expect(area.locator(".knob")).to_have_count(3); drag(g,area.locator("[data-track='1']").evaluate("n=>{const q=n.getPointAtLength(n.getTotalLength()/2);return [q.x,q.y]}")); assert len(runs(g)[0]["p"])==4,runs(g); g.click("text=Punkt löschen"); assert len(runs(g)[0]["p"])==3
    area.locator("[data-point='1']").click(); g.get_by_label("Bogen").check(); assert runs(g)[0]["p"][1][2]==0; g.get_by_label("Gerade",exact=True).check(); assert runs(g)[0]["p"][1][2]==1
    g.click("text=Gerader Stoß"); assert len(runs(g)[0]["p"])==2; expect(g.locator("text=Gerader Stoß")).to_be_disabled(); g.get_by_label("Bogen").check(); drag(g,(400,112),(400,90)); assert runs(g)[0]["p"][1][2]==0; g.click("[data-do=undo]"); g.click("[data-do=undo]"); g.get_by_label("Gerade",exact=True).check(); assert len(runs(g)[0]["p"])==3; area.locator("[data-point='1']").click()
    area.focus(); g.keyboard.press("Shift+ArrowLeft"); assert abs(runs(g)[0]["p"][1][0]-p[1][0]+10)<.2
    drag(g,L,(860,150)); drag(g,runs(g)[0]["p"][2][:2],(876,115)); assert runs(g)[0]["p"][2]==L+[1],runs(g)                                      # rastet im Loch ein
    ring=g.locator(".colors :checked + span"); off=ring.evaluate("n=>{const a=n.getBoundingClientRect(),b=n.querySelector('circle').getBoundingClientRect();return [a.x+a.width/2-b.x-b.width/2,a.y+a.height/2-b.y-b.height/2,a.width-a.height]}"); assert all(abs(v)<.3 for v in off),off     # Kreis sitzt mittig um die Farbe
    ring.locator("xpath=ancestor::fieldset").screenshot(path=f"/out/{ENG}-farben.png"); g.click("text=+ Neuer Lauf"); assert [r["farbe"] for r in runs(g)]==["#1C9412","#007FD0"]; expect(g.get_by_label("Grün",exact=True)).to_be_disabled()
    g.click("text=Neu zeichnen"); drag(g,(45,112)); g.click("text=Abbrechen >> nth=0"); assert len(runs(g)[1]["p"])==2
    g.click("text=Neu zeichnen"); [drag(g,q) for q in ((45,112),(300,68),(300,140))]; g.click("text=Punkt zurück"); [drag(g,q) for q in ((600,155),(879,112))]; p=runs(g)[1]["p"]; assert len(p)==4 and p[3]==L+[1],p; expect(g.locator("text=Neu zeichnen")).to_be_visible()
    # Ab hier neu: ab Punkt 2 im Bogen weiter, dann gerade; zurück und abbrechen lassen die alte Linie stehen
    old=runs(g)[1]["p"]; area.locator("[data-point='1']").click(); g.click("text=Ab hier neu"); expect(g.get_by_label("Bogen")).to_be_checked(); expect(g.locator("[data-for=n] [data-do=done]")).to_be_disabled(); drag(g,(500,90)); g.click("text=Punkt zurück"); expect(g.locator("[data-do=back]")).to_be_disabled(); g.click("text=Abbrechen >> nth=0"); assert runs(g)[1]["p"]==old
    area.locator("[data-point='1']").click(); g.click("text=Ab hier neu"); drag(g,(500,130)); g.get_by_label("Gerade",exact=True).check(); drag(g,(879,112)); p=runs(g)[1]["p"]; assert [q[2] for q in p]==[1,2,2,1] and p[:1]==old[:1] and p[3]==L+[1],p
    area.locator("[data-point='1']").click(); expect(g.get_by_label("Übergang")).to_be_checked(); g.get_by_label("Gerade",exact=True).check(); assert runs(g)[1]["p"][1][2]==1; g.click("[data-do=undo]"); expect(g.get_by_label("Übergang")).to_be_hidden(); assert runs(g)[1]["p"]==p; area.locator("[data-point='1']").click(); g.locator(".stage").screenshot(path=f"/out/{ENG}-anhang.png")
    # Mehrmals anhängen: kein Stück geht verloren, auch wenn dazwischen ein Punkt gewählt oder die Maus beim Tippen gezogen wird; das Ende bleibt im Loch
    n=len(p); g.click("text=Anhängen"); drag(g,(600,90)); drag(g,(640,130),(660,125)); g.click("[data-do=undo]"); drag(g,(640,130),(660,125)); g.click("[data-for=n] [data-do=done]"); q=runs(g)[1]["p"]; assert len(q)==n+2 and q[:2]==p[:2] and q[-1]==L+[1] and abs(q[-2][0]-660)<4,q
    area.locator("[data-point='1']").click(); g.click("text=Anhängen"); drag(g,(720,95)); drag(g,(879,112)); q2=runs(g)[1]["p"]; assert len(q2)==n+3 and [v[:2] for v in q2[:n+1]]==[v[:2] for v in q[:n+1]],(q,q2)
    drag(g,L,(820,150)); g.click("text=Anhängen"); drag(g,(860,120)); g.click("[data-for=n] [data-do=done]"); g.click("text=Anhängen"); drag(g,(840,90)); g.click("[data-for=n] [data-do=done]"); q=runs(g)[1]["p"]; assert len(q)==n+5 and abs(q[-3][0]-820)<4 and abs(q[-1][0]-840)<4,q      # ohne Loch am Ende: hinten dran
    for _ in range(5): g.click("[data-do=undo]")
    assert runs(g)[1]["p"]==p,runs(g)[1]["p"]
    g.click("[data-do=in]"); v=area.get_attribute("viewBox"); g.click("text=Ball rollen"); expect(g.locator(".goal")).to_be_visible(); assert float(area.get_attribute("viewBox").split()[2])>=999; g.click("text=Anhalten"); assert area.get_attribute("viewBox")==v; expect(g.locator(".goal")).to_have_count(0); g.click("[data-do=whole]")       # vergrößert: beim Rollen ganze Bahn, danach wieder der Ausschnitt
    g.fill("[name=r_name]","Über zwei Banden"); g.fill("[name=r_baelle]","Ball 7"); g.fill("[name=r_temperatur]","25 °C"); assert runs(g)[1]["temperatur"]=="25 °C"; g.fill("[name=r_mehr]","Schläger: hart\nWind beachten"); g.locator(".place-edit .spots").click(position={"x":29,"y":55}); r=runs(g)[1]
    assert len(r["abl"])==1 and abs(r["abl"][0][0]+1)<.05 and r["abl"][0][1]==0 and r["mehr"]==[{"k":"Schläger","v":"hart"},{"k":"","v":"Wind beachten"}],r
    # Die Linie beginnt nur an den Ablegepunkten: ziehen und Pfeiltasten springen von Punkt zu Punkt
    left=r["p"][0][:2]; assert left[0]==T[0] and 8<T[1]-left[1]<16,left; drag(g,left,(200,60)); assert runs(g)[1]["p"][0][:2]==left
    g.locator(".place-edit .spots").click(position={"x":55,"y":29}); expect(area.locator(".start")).to_have_count(2); drag(g,left,(75,112)); front=runs(g)[1]["p"][0][:2]; assert front[1]==T[1] and 8<front[0]-T[0]<16,front; area.locator("[data-point='0']").click(); expect(g.locator(".help")).to_contain_text("nur an einem Ablegepunkt"); g.locator(".stage").screenshot(path=f"/out/{ENG}-start.png")
    area.focus(); g.keyboard.press("ArrowRight"); assert runs(g)[1]["p"][0][:2]==left; g.locator(".place-edit .spots").click(position={"x":55,"y":29}); assert runs(g)[1]["p"][0][:2]==left and len(runs(g)[1]["abl"])==1
    g.click("text=Verdoppeln"); assert [r["name"] for r in runs(g)][2]=="Über zwei Banden (Kopie)" and runs(g)[2]["farbe"]=="#D8000F"; g.click("text=Weiter nach vorn"); assert runs(g)[1]["name"].endswith("(Kopie)"); g.click("[data-do=drop]"); assert len(runs(g))==2
    g.click("[data-do=in]"); g.click("[data-do=in]"); expect(g.locator("[data-do=whole]")).to_be_enabled(); g.click("[data-do=whole]"); assert abs(float(area.get_attribute("viewBox").split()[0]))<1
    g.click("[data-do=sketch]"); drag(g,(300,90),(340,100),(380,90)); expect(area.locator(".sketch")).to_have_count(1); g.click("[data-do=undo]"); expect(area.locator(".sketch")).to_have_count(0); g.click("[data-do=redo]"); expect(area.locator(".sketch")).to_have_count(1); g.click("[data-for=s] [data-do=done]")
    expect(g.locator("text=Grafik übernehmen")).to_be_disabled(); g.fill("[name=lane_name]","Gerade")
    # Entwurf übersteht das Schließen
    before=runs(g); g.fill("[name=notes]","Ball: mittelhart"); g.wait_for_timeout(600); g.reload(); assert runs(g)==[]; g.click("text=Entwurf laden"); assert runs(g)==before; expect(g.locator("[name=notes]")).to_have_value("Ball: mittelhart")
    num=lambda q: q.locator(".stage .run .line").evaluate_all("l=>l.map(n=>n.getAttribute('d').match(/[-0-9.]+/g).map(Number)).sort((a,b)=>a[2]-b[2])"); drawn=num(g)
    g.click("text=Plan speichern"); expect(g.locator(".note.ok")).to_contain_text("Bahn 1 gespeichert"); shown=num(g)
    assert len(shown)==2 and all(len(a)==len(b) and max(abs(x-y) for x,y in zip(a,b))<=.11 for a,b in zip(drawn,shown)),(drawn,shown)       # Server und Browser rechnen gleich
    g.click("text=Ball rollen"); expect(g.locator(".goal")).to_be_visible(); assert abs(float(g.locator(".goal").get_attribute("cx"))-L[0])<.1 and float(g.locator(".ball").get_attribute("r"))<7; g.wait_for_timeout(900); g.locator(".part:not([hidden]) .stage svg.plan").screenshot(path=f"/out/{ENG}-kugel.png"); expect(g.locator(".ball")).to_have_count(1); a=g.locator(".ball").get_attribute("cy"); g.wait_for_timeout(400); assert a!=g.locator(".ball").get_attribute("cy"); g.click("text=Anhalten"); expect(g.locator(".ball")).to_have_count(0)
    g.click("text=Plan bearbeiten"); expect(g.locator(".draft")).to_be_hidden(); g.click("text=Fassungen"); expect(g.locator(".version")).to_have_count(1); g.go_back(); g.go_back()
    g.click("[aria-label='Zu Bahn 2']"); expect(g.locator("h1")).to_have_text("Bahn 2"); g.go_back(); expect(g.locator("h1")).to_have_text("Bahn 1")
    b.goto(URL+"/pistenplaene/1/bahn/1"); expect(b.locator(".plan .run")).to_have_count(2); expect(b.locator("text=Plan bearbeiten")).to_have_count(0)
    # Lochplan: hinterer Teil der Bahn, Punkt antippen, Bereich umranden, Linie ziehen, speichern, ansehen
    now=".part:not([hidden]) "; g.goto(URL+"/pistenplaene/1/bahn/2"); expect(g.locator(now+"svg.plan")).to_have_count(1); g.get_by_label("Lochplan",exact=True).check(); expect(g.locator("text=Noch kein Lochplan")).to_be_visible(); g.click("text=Lochplan zeichnen"); expect(g.locator("[data-do=spot]")).to_be_visible(); target=lambda: g.evaluate("JSON.parse(document.querySelector('[name=target]').value)")
    assert float(area.get_attribute("viewBox").split()[0])>300; expect(g.locator("[data-do=add]")).to_be_hidden(); g.click("[data-do=spot]"); drag(g,(760,60)); q=target(); assert len(q)==1 and abs(q[0]["p"][0][0]-760)<4 and q[0]["p"][1]==L+[1] and q[0]["zone"]==[],q
    expect(g.locator(".panel h2")).to_have_text("Dieser Punkt"); expect(g.locator(".place-edit")).to_be_hidden(); drag(g,(820,86),(820,150)); assert len(target()[0]["p"])==3; drag(g,(760,60),(740,80)); assert abs(target()[0]["p"][0][0]-740)<4
    g.click("[data-do=area]"); drag(g,(900,140),(960,140),(960,180),(900,180),(900,145)); q=target(); assert len(q)==2 and len(q[1]["zone"])>8 and abs(q[1]["p"][0][0]-930)<6 and abs(q[1]["p"][0][1]-160)<6 and q[1]["name"]=="Bereich 1",q; expect(area.locator(".zone")).to_have_count(1); g.fill("[name=r_text]","Weich über die Bande")
    g.click("text=Bereich entfernen"); assert target()[1]["zone"]==[]; g.click("[data-do=undo]"); assert target()==[{**q[0]},{**q[1],"text":"Weich über die Bande"}]; g.locator(".stage").screenshot(path=f"/out/{ENG}-lochplan-edit.png")
    g.get_by_label("Ganze Bahn",exact=True).check(); expect(area.locator(".zone")).to_have_count(0); assert runs(g)==[]; expect(g.locator("[data-do=spot]")).to_be_hidden(); g.click("[data-do=undo]"); expect(area.locator(".zone")).to_have_count(1); g.click("[data-do=redo]"); g.get_by_label("Lochplan",exact=True).check()
    g.click("text=Plan speichern"); expect(g.locator(".note.ok")).to_contain_text("Bahn 2 gespeichert"); g.get_by_label("Lochplan",exact=True).check(); expect(g.locator("text=Weich über die Bande")).to_be_visible(); expect(g.locator(now+".zone")).to_have_count(1); g.click(now+"[data-do=roll]"); expect(g.locator(now+".goal")).to_be_visible(); g.locator(now+".stage").screenshot(path=f"/out/{ENG}-lochplan.png"); g.click("text=Anhalten"); g.click("text=Plan bearbeiten"); expect(area.locator(".zone")).to_have_count(1)
    # Foto im Hochformat vom Handy, mit dem Finger zeichnen
    tc=br.new_context(viewport={"width":390,"height":844},locale="de-DE",storage_state=c.storage_state(),has_touch=True); m=tc.new_page(); m.set_default_timeout(8000); m.goto(URL+"/pistenplaene/1/bahn/3/bearbeiten")
    m.set_input_files("[name=photo]","/photo.jpg"); m.click("text=Foto hochladen"); expect(m.locator(".note.ok")).to_contain_text("Foto gespeichert")
    m.click("text=+ Neuer Lauf"); m.click("text=Neu zeichnen"); r=m.locator(".stage svg.plan"); r.evaluate("n=>n.scrollIntoView()"); r=r.bounding_box()
    for x,y in ((.5,.85),(.4,.5),(.5,.22)): m.touchscreen.tap(r["x"]+x*r["width"],r["y"]+y*r["height"])
    m.click("[data-for=n] [data-do=done]"); m.evaluate("""()=>{const s=document.querySelector('.stage svg.plan'),t=s.querySelector('[data-track]'),q=t.getPointAtLength(t.getTotalLength()/2).matrixTransform(s.getScreenCTM());
      const f=(k,x,y)=>(k=='pointerdown'?t:s).dispatchEvent(new PointerEvent(k,{pointerId:9,pointerType:'touch',isPrimary:true,bubbles:true,clientX:x,clientY:y})); f('pointerdown',q.x,q.y); f('pointermove',q.x+12,q.y); f('pointermove',q.x+40,q.y); f('pointerup',q.x+40,q.y)}""")
    p=runs(m)[0]["p"]; assert len(p)==4 and p[1][2]==1,p; m.click("text=Punkt löschen"); m.click("text=Plan speichern"); expect(m.locator(".plan .run")).to_have_count(1); assert m.locator(".plan .line").get_attribute("d").count("C")==2       # Finger zieht die Linie selbst
    m.goto(URL+"/pistenplaene/1/bahn/1"); m.click("text=Ball rollen"); m.wait_for_timeout(900); m.locator(".part:not([hidden]) .stage svg.plan").screenshot(path=f"/out/{ENG}-kugel-handy.png")
    # Eigener Lageplan
    g.goto(URL+"/pistenplaene/1/lageplan"); g.set_input_files("[name=photo]","/photo.jpg"); g.click("text=Bild hochladen"); r=g.locator(".map"); r.click(position={"x":100,"y":100}); r.click(position={"x":200,"y":300}); expect(g.locator(".sign")).to_have_count(2)
    g.click("text=Lageplan speichern"); g.locator(".map .sign").nth(1).click(); expect(g.locator("h1")).to_have_text("Bahn 2")
    # Bahn um die Ecke: die erste Linie folgt ihr, Spiegeln nimmt sie mit; gleich weiter zur nächsten Bahn
    g.goto(URL+"/pistenplaene/1/bahn/9/bearbeiten"); g.click("text=+ Neuer Lauf"); assert len(runs(g)[0]["p"])==3; g.click("text=Speichern und weiter"); expect(g.locator("h1")).to_have_text("Bahn 10 bearbeiten")
    g.goto(URL+"/pistenplaene/1/bahn/9/bearbeiten"); y=runs(g)[0]["p"][2][1]; g.click("text=Bahn spiegeln"); expect(g.locator(".stage image")).to_have_attribute("href",re.compile("09m.svg")); assert abs(runs(g)[0]["p"][2][1]+y-float(g.locator(".stage svg.plan").get_attribute("data-height")))<.1
    for n in (5,13,16): g.goto(URL+f"/pistenplaene/1/bahn/{n}/bearbeiten"); g.click("text=+ Neuer Lauf"); g.click("text=Plan speichern"); expect(g.locator(".plan .run")).to_have_count(1)
    g.goto(URL+"/pistenplaene/1"); g.get_by_label("Linien ausblenden").check(); expect(g.locator(".tiles .run").first).to_be_hidden(); g.get_by_label("Linien ausblenden").uncheck()
    with g.expect_download(timeout=30000) as dl: g.click("text=PDF herunterladen")
    dl.value.save_as(f"/out/{ENG}-godesberg.pdf")
    # Freie Reihenfolge: nach dem Anlegen gleich alle Grafiken wählen, die Vorschau folgt der Auswahl
    g.goto(URL+"/anlagen/neu"); g.fill("[name=name]","Bodendorf"); g.click("button:has-text('Anlage anlegen')"); expect(g.locator("h1")).to_have_text("Bodendorf"); g.wait_for_load_state(); g.goto(URL+"/pistenplaene/neu"); g.select_option("[name=venue]",label="Bodendorf"); g.select_option("[name=system]","miniaturgolf"); g.click("button:has-text('Pistenplan anlegen')"); expect(g.locator("h1")).to_have_text("Grafiken der Bahnen")
    for n,k in ((1,"05"),(2,"18"),(3,"11")): g.select_option(f"[name=art_{n}]","miniaturgolf/"+k)
    pre=g.locator(".tiles li").nth(1); expect(pre.locator("image")).to_have_attribute("href",re.compile("miniaturgolf/18.svg")); assert g.request.get(URL+pre.locator("image").get_attribute("href")).status==200; g.select_option("[name=art_2]",""); expect(pre.locator("image")).to_have_count(0); expect(pre.locator(".lane")).to_have_count(1); g.select_option("[name=art_2]","miniaturgolf/18")
    g.screenshot(path=f"/out/{ENG}-hell-grafiken-neu.png"); g.click("text=Grafiken speichern"); expect(g.locator(".note.ok")).to_contain_text("3 Bahnen"); expect(g.locator(".tiles image")).to_have_count(3)
    g.click("text=Bahn 2 >> nth=0"); g.click("text=Plan bearbeiten"); g.click("text=+ Neuer Lauf"); assert len(runs(g)[0]["p"])==3; g.click("text=Plan speichern"); expect(g.locator(".plan .run")).to_have_count(1)
    # Abschlagfeld: Rechteck bei Miniaturgolf, Blech bei Filz; Tippen daneben landet am Rand, noch einmal tippen entfernt
    def tee(sys,x,y):
        box=g.locator(".place-edit .spots"); abl=lambda: runs(g)[0]["abl"]; box.click(position={"x":55+x*26.4,"y":(67.1 if sys=="filz" else 55)-y*26.4}); a=abl(); g.locator(".place-edit").screenshot(path=f"/out/{ENG}-feld-{sys}.png"); return a
    g.goto(URL+"/pistenplaene/2/bahn/2/bearbeiten"); a=tee("miniaturgolf",1.8,-.8); assert len(a)==1 and abs(a[0][0]-1.25)<.01 and abs(a[0][1]+.8)<.05,a; assert len(tee("miniaturgolf",-1,.6))==2; assert len(tee("miniaturgolf",-1,.6))==1; tee("miniaturgolf",0,0); g.click("text=Plan speichern"); expect(g.locator(".place-at .spots g circle")).to_have_count(2); g.screenshot(path=f"/out/{ENG}-feld-seite.png")
    g.goto(URL+"/pistenplaene/neu"); g.select_option("[name=venue]",label="Bodendorf"); g.select_option("[name=system]","filz"); g.click("button:has-text('Pistenplan anlegen')"); g.select_option("[name=art_1]","filz/01"); g.click("text=Grafiken speichern"); expect(g.locator("h1")).to_have_text("Bodendorf · Filz"); fid=re.search(r"pistenplaene/(\d+)",g.url)[1]
    g.goto(URL+f"/pistenplaene/{fid}/bahn/1/bearbeiten"); g.click("text=+ Neuer Lauf"); a=tee("filz",.1,1.5); assert a==[[0,1]],a; a=tee("filz",.5,-.5); assert len(a)==2 and abs(a[1][0]-.5)<.05,a; g.click("text=Plan speichern"); expect(g.locator(".place-at .plate")).to_have_count(1)
    with g.expect_download(timeout=30000) as dl: g.goto(URL+f"/pistenplaene/{fid}") and g.click("text=PDF herunterladen")
    dl.value.save_as(f"/out/{ENG}-filz.pdf"); g.goto(URL+f"/pistenplaene/{fid}/bearbeiten"); g.click("summary"); g.click("text=Endgültig löschen"); expect(g.locator("h1")).to_have_text("Pistenpläne"); g.wait_for_load_state()       # sonst bricht der nächste Sprung das Laden ab, und WebKit meldet Fehler
    g.goto(URL+"/pistenplaene/neu"); g.select_option("[name=venue]",label="Godesberg, Bonn"); g.fill("[name=name]","Turnier 2027"); g.click("button:has-text('Pistenplan anlegen')"); expect(g.locator("h1")).to_have_text("Godesberg · Turnier 2027")
    g.goto(URL+"/pistenplaene/"); assert g.locator("h2").all_inner_texts()==["Bodendorf","Godesberg Bonn"] and g.locator(".list b").all_inner_texts()==["Miniaturgolf (Eternit)","Beton","Turnier 2027"]
    # Anlagen nach Bundesland filtern
    g.goto(URL+"/anlagen/1/bearbeiten"); g.select_option("[name=state]","Nordrhein-Westfalen"); g.click("text=Anlage speichern"); expect(g.locator(".head p")).to_have_text("Bonn · Nordrhein-Westfalen"); g.goto(URL+"/anlagen/"); expect(g.locator(".list b")).to_have_count(2)
    g.select_option("[name=state]","Nordrhein-Westfalen"); g.click("button:has-text('Filtern')"); expect(g.locator(".list b")).to_have_text(["Godesberg"]); expect(g.locator("[name=state]")).to_have_value("Nordrhein-Westfalen")
    # Ballverwaltung: Lackierung ergänzen, Ball anlegen, suchen, filtern, bearbeiten, löschen
    g.goto(URL+"/"); g.click("nav >> text=Ballverwaltung"); expect(g.locator("h2")).to_have_text("Noch kein Ball"); g.click("text=Lackierungen"); g.fill("[name=name]","Glitzerlack"); g.click("text=Lackierung hinzufügen"); expect(g.locator(".list .item")).to_have_count(8)
    for mk,se,na,bo,fi in (("3D","Classic","Testball Eins","12,5","Raulack"),("Reisinger","","Testball Zwei","45","Lackiert"),("3D","","Testball Drei","","")):
        g.goto(URL+"/baelle/neu")
        for k,x in (("maker",mk),("series",se),("name",na),("bounce",bo),("hardness","68"),("weight","36"),("bought","2025-03-09"),("price","14,90")): g.fill(f"[name={k}]",x)
        g.select_option("[name=size]","Klein")
        if fi: g.select_option("[name=finish_id]",label=fi)
        g.click("button:has-text('Ball anlegen')"); expect(g.locator("h1")).to_have_text(na)
    expect(g.locator(".facts")).to_contain_text("09.03.2025"); expect(g.locator(".facts")).to_contain_text("14,90 €"); names=g.locator(":is(.list, .data) b")
    g.goto(URL+"/baelle/"); expect(names).to_have_text(["3D","Reisinger"]); g.click(".list a >> text=3D"); expect(names).to_have_text(["Ohne Serie","Classic"]); g.click(".list a >> text=Classic"); expect(names).to_have_text(["Testball Eins"]); g.click(".crumbs a >> text=Ballverwaltung"); g.click("text=Alle Bälle"); expect(names).to_have_text(["Testball Drei","Testball Eins","Testball Zwei"]); g.click("summary"); g.fill("[name=bounce_min]","10"); g.fill("[name=bounce_max]","20"); g.click("text=Filter anwenden"); expect(names).to_have_text(["Testball Eins"]); g.click("text=Filter zurücksetzen"); g.fill("[name=q]","eins"); g.click("button:has-text('Suchen')"); expect(names).to_have_text(["Testball Eins"]); g.click("text=Filter zurücksetzen"); g.click("summary"); g.select_option("[name=finish]",label="Lackiert"); g.click("button:has-text('Suchen')"); expect(names).to_have_text(["Testball Zwei"])
    g.click(".data a"); g.click("text=Ball bearbeiten"); g.fill("[name=weight]","380"); g.click("text=Ball speichern"); expect(g.locator(".note.error")).to_contain_text("zwischen 1 und 200"); expect(g.locator("[name=weight]")).to_have_value("380"); g.fill("[name=weight]","40"); g.select_option("[name=size]","Groß"); g.click("text=Ball speichern"); expect(g.locator(".facts")).to_contain_text("Groß")
    # Ball in einen Lauf einfügen: hängt eine Zeile an, Rückgängig nimmt sie weg
    g.goto(URL+"/pistenplaene/1/bahn/1/bearbeiten"); area=g.locator("[name=r_baelle]"); old=area.input_value(); one="3D Classic Testball Eins (12,5 cm, 68 Shore, 36 g, Klein, Raulack)"; g.fill("[name=ball]","Testball"); expect(area).to_have_value(old); g.fill("[name=ball]",one); new=(old+"\n"+one).strip(); expect(area).to_have_value(new); expect(g.locator("[name=ball]")).to_have_value("")
    g.click("[data-do=undo]"); expect(area).to_have_value(old); g.click("[data-do=redo]"); expect(area).to_have_value(new); g.click("text=Plan speichern"); expect(g.locator(".part[data-part=runs] .facts .lines").first).to_contain_text(one)
    g.goto(URL+"/baelle/3"); g.click("summary"); g.click("text=Endgültig löschen"); expect(names).to_have_count(2); g.wait_for_load_state()
    # Ergebnisse: jeder für sich, schnelle Eingabe, Einfügen, Entwurf übersteht Neuladen, Turnier mit Rangliste, Statistik
    total=g.locator("[data-sum]"); cell=lambda q,n: q.locator(f"[name=s_{n}]")
    def paste(q,n,text): cell(q,n).evaluate("(e,t)=>{const d=new DataTransfer();d.setData('text/plain',t);const p=new ClipboardEvent('paste',{bubbles:true,cancelable:true});Object.defineProperty(p,'clipboardData',{value:d});e.dispatchEvent(p)}",text)
    g.goto(URL+"/pistenplaene/1"); g.click(".head a:has-text('Ergebnisse')"); expect(g.locator("main")).to_contain_text("Keine Runde passt")
    g.goto(URL+"/ergebnisse/neu"); g.select_option("[name=venue_id]","1"); g.select_option("[name=system]","beton"); g.click("text=Weiter zum Spielzettel"); expect(cell(g,1)).to_be_focused()
    g.keyboard.type("111"); expect(cell(g,4)).to_be_focused(); g.keyboard.type("9x"); expect(cell(g,4)).to_have_value(""); g.keyboard.type("2222"); expect(total).to_have_text("11 auf 7 von 18 Bahnen"); g.keyboard.press("Backspace"); expect(cell(g,7)).to_be_focused(); expect(cell(g,7)).to_have_value("")
    paste(g,7,"2 2 2\n2 x"); expect(g.locator("#sheet-hint")).to_contain_text("Nicht eingefügt"); expect(cell(g,7)).to_have_value(""); paste(g,7,"222 222 222 222 36"); expect(g.locator("#sheet-hint")).to_have_text("12 Bahnen eingefügt, 2 überzählige Zahlen weggelassen."); expect(total).to_have_text("33 auf 18 von 18 Bahnen"); expect(g.locator("text=Runde speichern")).to_be_focused()
    g.reload(); expect(total).to_have_text("33 auf 18 von 18 Bahnen"); g.screenshot(path=f"/out/{ENG}-zettel-voll.png",full_page=True); g.click("text=Runde speichern"); expect(g.locator("h1")).to_have_text("Ada Admin: 33")
    g.goto(URL+"/ergebnisse/"); g.click("text=Runde erfassen"); expect(total).to_have_text(""); paste(g,1,"111"+"2"*15); g.keyboard.press("Enter"); expect(g.locator(".note.warn")).to_contain_text("gleichem Ergebnis"); g.check("text=Ja, trotzdem speichern"); g.click("text=Runde speichern"); expect(g.locator("h1")).to_have_text("Ada Admin: 33")
    g.goto(URL+"/ergebnisse/neu"); name=g.get_by_label("Name des Turniers"); expect(name).to_be_hidden(); g.select_option("[name=kind]","neu"); expect(name).to_be_visible(); paste(g,1,"4"*18); g.screenshot(path=f"/out/{ENG}-neues-turnier.png",full_page=True); g.click("text=Runde speichern"); expect(g.locator(".note.error")).to_contain_text("Name des Turniers fehlt"); expect(cell(g,18)).to_have_value("4")
    name.fill("Clubabend"); g.click("text=Runde speichern"); expect(g.locator("h1")).to_have_text("Clubabend"); g.goto(URL+"/ergebnisse/2")
    g.click("text=Runde bearbeiten"); cell(g,1).fill("4"); g.click("text=Runde speichern"); expect(g.locator("h1")).to_have_text("Ada Admin: 36")
    g.goto(URL+"/ergebnisse/turniere/neu"); g.fill("[name=name]","Vereinsmeisterschaft"); g.select_option("[name=venue_id]","1"); g.select_option("[name=system]","beton"); g.fill("[name=rounds]","2"); expect(g.locator("main [type=checkbox]")).to_have_count(0); g.screenshot(path=f"/out/{ENG}-turnier-neu.png",full_page=True); g.click("button:has-text('Turnier anlegen')"); expect(g.locator("h1")).to_have_text("Vereinsmeisterschaft")
    g.click("text=Meine Runde 1 erfassen"); paste(g,1,"3"*18); g.click("text=Runde speichern"); expect(g.locator(".data tbody tr").first).to_have_text(re.compile(r"^1\s*Ada Admin")); expect(g.locator("text=Runde 1 erfassen")).to_have_count(0); expect(g.locator("text=Runde 2 erfassen")).to_have_count(1)
    g.goto(URL+"/ergebnisse/link"); g.fill("[name=url]","https://example.org/x"); g.click("text=Ergebnis übernehmen"); expect(g.locator(".note.error")).to_contain_text("kein Link")
    st=c.storage_state(); pages={"e-liste":"/ergebnisse/","e-filter":"/ergebnisse/?player=1","e-wahl":"/ergebnisse/neu?venue_id=1","e-zettel":"/ergebnisse/neu?venue_id=1&system=beton&lanes=18","e-link":"/ergebnisse/link","e-runde":"/ergebnisse/1","e-edit":"/ergebnisse/1/bearbeiten","e-turniere":"/ergebnisse/turniere/","e-turnier":"/ergebnisse/turniere/1","e-turnier-edit":"/ergebnisse/turniere/1/bearbeiten","e-statistik":"/ergebnisse/statistik","e-bahnen":"/ergebnisse/statistik?venue=1&system=beton","b-liste":"/baelle/","b-serien":"/baelle/?maker=3D","b-alle":"/baelle/?q=","b-filter":"/baelle/?q=&bounce_min=10","b-leer":"/baelle/?q=xyz","b-ball":"/baelle/1","b-edit":"/baelle/1/bearbeiten","b-lack":"/baelle/lackierungen","v-liste":"/anlagen/","v-anlage":"/anlagen/1","v-edit":"/anlagen/1/bearbeiten","plan-neu":"/pistenplaene/neu","grafiken":"/pistenplaene/2/grafiken","start":"/","anlagen":"/pistenplaene/","anlage":"/pistenplaene/1","anlage-edit":"/pistenplaene/1/bearbeiten","bahn":"/pistenplaene/1/bahn/1","lochplan":"/pistenplaene/1/bahn/2#lochplan","lochplan-edit":"/pistenplaene/1/bahn/2/bearbeiten#lochplan","bahn-edit":"/pistenplaene/1/bahn/1/bearbeiten","bahn-foto":"/pistenplaene/1/bahn/3/bearbeiten","fassungen":"/pistenplaene/1/bahn/1/fassungen","lageplan":"/pistenplaene/1/lageplan","bahn13":"/pistenplaene/1/bahn/13","bahn13-edit":"/pistenplaene/1/bahn/13/bearbeiten","konto":"/konto","benutzer":"/verwaltung/benutzer","benutzer-neu":"/verwaltung/benutzer/neu","benutzer-1":"/verwaltung/benutzer/2","gruppen":"/verwaltung/gruppen","gruppe":"/verwaltung/gruppen/1","rollen":"/verwaltung/rollen","rolle":"/verwaltung/rollen/1","einstellungen":"/verwaltung/einstellungen","email":"/verwaltung/e-mail","design":"/verwaltung/design"}
    for name,w,h,dark in (("hell",1280,860,0),("dunkel",1280,860,1),("tablet",820,1180,0),("handy",390,844,0),("handydunkel",390,844,1)):
        k=br.new_context(viewport={"width":w,"height":h},locale="de-DE",color_scheme="dark" if dark else "light",storage_state=st); q=k.new_page()
        for n,u in pages.items():
            q.goto(URL+u); r=q.evaluate(JS)
            if r["bad"] or r["wide"]>0: found.append((name,n,r))
            q.screenshot(path=f"/out/{ENG}-{name}-{n}.png",full_page=True)
        k.clear_cookies(); q.goto(URL+"/anmelden"); q.screenshot(path=f"/out/{ENG}-{name}-anmelden.png"); r=q.evaluate(JS)
        if r["bad"] or r["wide"]>0: found.append((name,"anmelden",r))
    errs=[x for x in errs if ENG!="webkit" or "stylesheet" not in x]      # Playwright selbst fügt für Bildschirmfotos Stile ein, die unsere CSP ablehnt
    assert not found and not errs,(found,errs); print(ENG,"OK")
