"""Exercise GTK4 with an isolated database, using actual widgets under Xvfb."""
import os,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from localcite.gui import App,Window,Gtk,GLib
from localcite.library import Library
from localcite.model import Reference

with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/"test.sqlite3"
    with Library(p) as lib:
        lib.import_refs([Reference("Alpha",["A, B"],"2024",doi="10.1000/a"),Reference("Beta",year="2025")],"Test","test.ris")
    app=App(p)
    failures=[]
    def test():
        try:
            w=app.get_active_window()
            assert isinstance(w,Window)
            assert len(w.lib.find())==2
            assert w.active_id is not None
            w.search.set_text("Alpha");w.refresh()
            assert len(w.current_refs())==1
            assert w.get_val("title")=="Alpha"
            w.set_val("notes","GTK smoke test");w.save()
            assert w.lib.get(w.active_id).notes=="GTK smoke test"
            w.copy_bibliography()
            assert w.lib.find("Alpha")[0].title=="Alpha"
            w.search.set_text("");w.refresh();w.change_sort("title");assert w.refs.get_first_child().ref_id==w.lib.find("Alpha")[0].id
            w.view_mode.set_selected(1);assert not w.compact
            w.view_mode.set_selected(0);assert w.compact
            w.library_path=str(p)
        except Exception as e:
            failures.append(e)
        app.quit()
        return False
    app.connect("activate",lambda *_: GLib.timeout_add(500,test))
    app.run([])
    if failures:raise failures[0]
    print("GTK4 smoke test passed")
