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
        g.on("console",lambda m:m.type=="error" and errs.append(m.text)); return c,g
    c,g=ctx(); g.goto(f"{URL}/einrichten?code={CODE}"); g.screenshot(path=f"/out/{ENG}-setup.png")
    for k,v in dict(name="Ada Admin",username="ada",password=PW,repeat=PW).items(): g.fill(f"[name={k}]",v)
    g.click("main button"); expect(g.locator("h1")).to_have_text("Hallo Ada Admin")
    g.click("text=Verwaltung"); g.click("text=Konto anlegen"); g.fill("[name=name]","Bob Beispiel"); g.fill("[name=username]","bob"); start=g.input_value("[name=password]"); g.check("text=Mitglieder"); g.click("button:has-text('Konto anlegen')")
    expect(g.locator(".note.ok")).to_contain_text("angelegt")
    c2,b=ctx(); b.goto(URL); b.fill("[name=ident]","bob"); b.fill("[name=password]",start); b.click("main button"); expect(b.locator(".note.warn")).to_be_visible()
    b.fill("[name=current]",start); b.fill("[name=password]",PW); b.fill("[name=repeat]",PW); b.click("main button"); expect(b.locator("h1")).to_have_text("Hallo Bob Beispiel")
    b.click(".modules a"); expect(b.locator("h1")).to_have_text("Pistenpläne"); b.go_back(); expect(b.locator("h1")).to_have_text("Hallo Bob Beispiel"); expect(b.locator("text=Verwaltung")).to_have_count(0)
    g.click(".tabs >> text=Gruppen"); g.click("text=Gruppe anlegen"); g.fill("[name=name]","Vorstand"); g.select_option("[name=role_benutzer]",label="Lesen – Nur ansehen"); g.check("text=Bob Beispiel"); g.click("text=Gruppe speichern")
    b.reload(); expect(b.locator("text=Verwaltung")).to_be_visible()
    g.click("text=Vorstand >> nth=-1"); g.click("summary"); expect(g.locator("button:has-text('Endgültig')")).to_be_visible()
    # Pistenplan: Anlage anlegen, mit Mausziehen zeichnen, speichern, ansehen
    g.goto(URL+"/pistenplaene/"); g.click("text=Anlage anlegen"); g.fill("[name=name]","Godesberg"); g.fill("[name=place]","Bonn"); g.click("button:has-text('Anlage anlegen')"); expect(g.locator(".tiles li")).to_have_count(18)
    g.click("text=Bahn 1 >> nth=0"); g.click("text=Plan bearbeiten"); area=g.locator(".stage svg.plan")
    def drag(q,*pts):
        q.locator(".stage svg.plan").scroll_into_view_if_needed(); r=q.locator(".stage svg.plan").bounding_box(); v=[float(x) for x in q.locator(".stage svg.plan").get_attribute("viewBox").split()]
        xy=[(r["x"]+(x-v[0])/v[2]*r["width"],r["y"]+(y-v[1])/v[3]*r["height"]) for x,y in pts]
        q.mouse.move(*xy[0]); q.mouse.down(); [q.mouse.move(*p,steps=5) for p in xy[1:]]; q.mouse.up()
    runs=lambda q: q.evaluate("JSON.parse(document.querySelector('[name=runs]').value)")
    g.click("text=Neuer Lauf"); expect(area.locator("[data-point]")).to_have_count(2); p=runs(g)[0]["p"]; assert p==[[500,1770,1],[500,480,1]],p
    drag(g,(500,1125),(690,1100)); p=runs(g)[0]["p"]; assert len(p)==3 and p[1][2]==0 and abs(p[1][0]-690)<8,p                      # kleiner Kreis: Punkt einfügen und ziehen
    g.get_by_label("Bande").check(); assert runs(g)[0]["p"][1][2]==1
    area.focus(); g.keyboard.press("Shift+ArrowLeft"); assert abs(runs(g)[0]["p"][1][0]-p[1][0]+10)<.2
    drag(g,(500,480),(505,470)); drag(g,runs(g)[0]["p"][2][:2],(520,490)); assert runs(g)[0]["p"][2]==[500,480,1],runs(g)            # rastet im Loch ein
    g.click("text=Neuer Lauf"); assert [r["farbe"] for r in runs(g)]==["#1C9412","#007FD0"]; expect(g.get_by_label("Grün",exact=True)).to_be_disabled()
    g.get_by_label("Neu zeichnen").check(); [drag(g,q) for q in ((430,1760),(260,1000),(740,700),(500,480))]; p=runs(g)[1]["p"]; assert len(p)==4 and p[3]==[500,480,1],p; expect(g.get_by_label("Linie bearbeiten")).to_be_checked()
    g.fill("[name=r_name]","Über zwei Banden"); g.fill("[name=r_baelle]","Ball 7"); g.fill("[name=r_mehr]","Schläger: hart\nWind beachten"); g.locator(".place-edit .spots").click(position={"x":29,"y":55}); r=runs(g)[1]
    assert len(r["abl"])==1 and abs(r["abl"][0][0]+1)<.05 and r["abl"][0][1]==0 and r["mehr"]==[{"k":"Schläger","v":"hart"},{"k":"","v":"Wind beachten"}],r
    g.click("[data-do=in]"); g.click("[data-do=in]"); expect(g.locator("[data-do=whole]")).to_be_enabled(); g.click("[data-do=whole]"); assert area.get_attribute("viewBox").split()[1]=="0.00"
    g.get_by_label("Skizze").check(); drag(g,(300,1300),(400,1320),(500,1300)); expect(area.locator(".sketch")).to_have_count(1); g.click("text=Rückgängig"); expect(area.locator(".sketch")).to_have_count(0); g.click("text=Wiederholen"); expect(area.locator(".sketch")).to_have_count(1)
    g.click("text=Lauf löschen"); assert len(runs(g))==1; g.click("text=Rückgängig"); assert len(runs(g))==2
    # Entwurf übersteht das Schließen
    before=runs(g); g.fill("[name=notes]","Ball: mittelhart"); g.wait_for_timeout(600); g.reload(); assert runs(g)==[]; g.click("text=Entwurf laden"); assert runs(g)==before; expect(g.locator("[name=notes]")).to_have_value("Ball: mittelhart")
    g.get_by_label("Linie bearbeiten").check(); num=lambda q: q.locator(".stage .run .line").evaluate_all("l=>l.map(n=>n.getAttribute('d').match(/[-0-9.]+/g).map(Number)).sort((a,b)=>a[2]-b[2])"); drawn=num(g)
    g.click("text=Plan speichern"); expect(g.locator(".note.ok")).to_contain_text("Bahn 1 gespeichert"); shown=num(g)
    assert len(shown)==2 and all(len(a)==len(b) and max(abs(x-y) for x,y in zip(a,b))<=.11 for a,b in zip(drawn,shown)),(drawn,shown)       # Server und Browser rechnen gleich
    g.click("text=Ball rollen"); expect(g.locator(".ball")).to_have_count(1); a=g.locator(".ball").get_attribute("cy"); g.wait_for_timeout(400); assert a!=g.locator(".ball").get_attribute("cy"); g.click("text=Anhalten"); expect(g.locator(".ball")).to_have_count(0)
    g.click("text=Plan bearbeiten"); expect(g.locator(".draft")).to_be_hidden(); g.click("text=Fassungen"); expect(g.locator(".version")).to_have_count(1); g.go_back(); g.go_back()
    g.click("text=Bahn 2 →"); expect(g.locator("h1")).to_have_text("Bahn 2"); g.go_back(); expect(g.locator("h1")).to_have_text("Bahn 1")
    b.goto(URL+"/pistenplaene/1/bahn/1"); expect(b.locator(".plan .run")).to_have_count(2); expect(b.locator("text=Plan bearbeiten")).to_have_count(0)
    # Foto im Hochformat vom Handy, mit dem Finger zeichnen
    tc=br.new_context(viewport={"width":390,"height":844},locale="de-DE",storage_state=c.storage_state(),has_touch=True); m=tc.new_page(); m.set_default_timeout(8000); m.goto(URL+"/pistenplaene/1/bahn/3/bearbeiten")
    m.set_input_files("[name=photo]","/photo.jpg"); m.click("text=Foto hochladen"); expect(m.locator(".note.ok")).to_contain_text("Foto gespeichert")
    m.click("text=Neuer Lauf"); m.get_by_label("Neu zeichnen").check(); r=m.locator(".stage svg.plan"); r.evaluate("n=>n.scrollIntoView()"); r=r.bounding_box()
    for x,y in ((.5,.85),(.4,.5),(.5,.22)): m.touchscreen.tap(r["x"]+x*r["width"],r["y"]+y*r["height"])
    m.click("text=Plan speichern"); expect(m.locator(".plan .run")).to_have_count(1); assert m.locator(".plan .line").get_attribute("d").count("C")==2
    # Eigener Lageplan
    g.goto(URL+"/pistenplaene/1/lageplan"); g.set_input_files("[name=photo]","/photo.jpg"); g.click("text=Bild hochladen"); r=g.locator(".map"); r.click(position={"x":100,"y":100}); r.click(position={"x":200,"y":300}); expect(g.locator(".sign")).to_have_count(2)
    g.click("text=Lageplan speichern"); g.locator(".map .sign").nth(1).click(); expect(g.locator("h1")).to_have_text("Bahn 2")
    # Mitgelieferte Anlage mit Karte und PDF
    g.goto(URL+"/pistenplaene/neu"); g.click("text=Vogelheim übernehmen"); expect(g.locator(".map .sign")).to_have_count(18); g.get_by_label("Linien ausblenden").check(); expect(g.locator(".map .run").first).to_be_hidden(); g.get_by_label("Linien ausblenden").uncheck()
    with g.expect_download(timeout=30000) as dl: g.click("text=PDF herunterladen")
    dl.value.save_as(f"/out/{ENG}-vogelheim.pdf"); g.goto(URL+"/pistenplaene/1")
    with g.expect_download(timeout=30000) as dl: g.click("text=PDF herunterladen")
    dl.value.save_as(f"/out/{ENG}-godesberg.pdf")
    st=c.storage_state(); pages={"start":"/","anlagen":"/pistenplaene/","anlage":"/pistenplaene/1","anlage-edit":"/pistenplaene/1/bearbeiten","bahn":"/pistenplaene/1/bahn/1","bahn-edit":"/pistenplaene/1/bahn/1/bearbeiten","bahn-foto":"/pistenplaene/1/bahn/3/bearbeiten","fassungen":"/pistenplaene/1/bahn/1/fassungen","lageplan":"/pistenplaene/1/lageplan","vogelheim":"/pistenplaene/2","kastenpass":"/pistenplaene/2/bahn/9","kastenpass-edit":"/pistenplaene/2/bahn/9/bearbeiten","konto":"/konto","benutzer":"/verwaltung/benutzer","benutzer-neu":"/verwaltung/benutzer/neu","benutzer-1":"/verwaltung/benutzer/2","gruppen":"/verwaltung/gruppen","gruppe":"/verwaltung/gruppen/1","rollen":"/verwaltung/rollen","rolle":"/verwaltung/rollen/1","einstellungen":"/verwaltung/einstellungen","email":"/verwaltung/e-mail","design":"/verwaltung/design"}
    for name,w,h,dark in (("hell",1280,860,0),("dunkel",1280,860,1),("handy",390,844,0),("handydunkel",390,844,1)):
        k=br.new_context(viewport={"width":w,"height":h},locale="de-DE",color_scheme="dark" if dark else "light",storage_state=st); q=k.new_page()
        for n,u in pages.items():
            q.goto(URL+u); r=q.evaluate(JS)
            if r["bad"] or r["wide"]>0: found.append((name,n,r))
            q.screenshot(path=f"/out/{ENG}-{name}-{n}.png",full_page=True)
        k.clear_cookies(); q.goto(URL+"/anmelden"); q.screenshot(path=f"/out/{ENG}-{name}-anmelden.png"); r=q.evaluate(JS)
        if r["bad"] or r["wide"]>0: found.append((name,"anmelden",r))
    errs=[x for x in errs if ENG!="webkit" or "stylesheet" not in x]      # Playwright selbst fügt für Bildschirmfotos Stile ein, die unsere CSP ablehnt
    assert not found and not errs,(found,errs); print(ENG,"OK")
