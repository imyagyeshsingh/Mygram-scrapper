() => {
                            const anchors = Array.from(document.querySelectorAll('a'));
                            const items = [];
                            const seen = new Set();
                            for (const a of anchors) {
                                if (!a.href) continue;
                                let sc = null;
                                if (a.href.includes('/reel/')) {
                                    try { sc = a.href.split('/reel/')[1].split('/')[0].split('?')[0]; } catch(e) {}
                                } else if (a.href.includes('v=')) {
                                    try { sc = a.href.split('v=')[1].split('&')[0].split('/')[0]; } catch(e) {}
                                }
                                if (!sc || seen.has(sc)) continue;
                                seen.add(sc);
                                let playsText = "0";
                                const selfText = (a.innerText || "").trim();
                                if (selfText.match(/^[0-9]+(\\.[0-9]+)?\\s*[\\p{L}\\p{M}\\s]{0,12}$/ui)) {
                                    playsText = selfText;
                                } else {
                                    let p = a.parentElement;
                                    for (let i = 0; i < 6; i++) {
                                        if (!p) break;
                                        const t = p.innerText || "";
                                        if (t.length > 0 && t.length < 250) {
                                            for (const line of t.split('\\n').map(l => l.trim())) {
                                                if (line.match(/^[0-9]+(\\.[0-9]+)?\\s*[\\p{L}\\p{M}\\s]{0,12}$/ui)) {
                                                    playsText = line;
                                                    break;
                                                }
                                            }
                                        }
                                        if (playsText !== "0") break;
                                        p = p.parentElement;
                                    }
                                }
                                items.push({ shortcode: sc, url: 'https://www.facebook.com/reel/' + sc + '/', playsText: playsText });
                            }
                            return items;
                        }