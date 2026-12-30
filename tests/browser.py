"""Echter Browser gegen eine frische Umgebung (siehe README): Einrichtung, Konto, Rechte; dazu jede Seite hell, dunkel und am Handy
mit Bildschirmfoto nach /out und Prüfung auf Überbreite und Kontrast (mindestens 4,5:1)."""
import os
from playwright.sync_api import sync_playwright, expect
URL,CODE,ENG=os.environ["URL"],os.environ["CODE"],os.environ["ENG"]; PW="ein-gutes-passwort"
JS="""() => { const lum=c=>{const v=c.map(x=>{x/=255;return x<=.03928?x/12.92:((x+.055)/1.055)**2.4});return .2126*v[0]+.7152*v[1]+.0722*v[2]};
 const cv=document.createElement('canvas').getContext('2d',{willReadFrequently:true}); const rgb=s=>{cv.clearRect(0,0,1,1);cv.fillStyle=s;cv.fillRect(0,0,1,1);const d=cv.getImageData(0,0,1,1).data;return [...d]};
 const bad=[]; for(const e of document.querySelectorAll('body *')){ if(![...e.childNodes].some(n=>n.nodeType==3&&n.textContent.trim())||!e.checkVisibility()||e.closest('.hide'))continue;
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
    st=c.storage_state(); pages={"start":"/","konto":"/konto","benutzer":"/verwaltung/benutzer","benutzer-neu":"/verwaltung/benutzer/neu","benutzer-1":"/verwaltung/benutzer/2","gruppen":"/verwaltung/gruppen","gruppe":"/verwaltung/gruppen/1","rollen":"/verwaltung/rollen","rolle":"/verwaltung/rollen/1","einstellungen":"/verwaltung/einstellungen","email":"/verwaltung/e-mail","design":"/verwaltung/design"}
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
