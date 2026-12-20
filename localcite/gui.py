"""GTK4 desktop client; all library operations remain on the local filesystem."""
from __future__ import annotations
import gettext, os, sqlite3, sys
from pathlib import Path
import gi
gi.require_version("Gtk","4.0")
from gi.repository import Gtk,Gdk,Gio,GLib,Pango
from .library import Library
from .formats import load,ris,enw,bibtex
from .styles import bibliography,citation
from .model import Reference
from . import __version__

ZH = os.environ.get("LANG","").startswith("zh") or os.environ.get("LC_ALL","").startswith("zh")
def tr(en,zh):return zh if ZH else en
def label(text,css=None):
    l=Gtk.Label(label=text,xalign=0)
    if css:l.add_css_class(css)
    return l
def button(text,callback,css=None):
    b=Gtk.Button(label=text);b.connect("clicked",callback)
    if css:b.add_css_class(css)
    return b
def scroll(widget,hexpand=True):
    s=Gtk.ScrolledWindow();s.set_policy(Gtk.PolicyType.AUTOMATIC,Gtk.PolicyType.AUTOMATIC)
    s.set_child(widget);s.set_hexpand(hexpand);s.set_vexpand(True);return s
def box(orient=Gtk.Orientation.VERTICAL,space=6):return Gtk.Box(orientation=orient,spacing=space)
def margin(w,n=12):
    w.set_margin_start(n);w.set_margin_end(n);w.set_margin_top(n);w.set_margin_bottom(n);return w

FIELD_LABELS=[
 ("title","Title","题名"),("authors","Authors (one per line or semicolon)","作者（分行或分号）"),
 ("year","Year","年份"),("journal","Journal / source","期刊 / 来源"),("volume","Volume","卷"),("issue","Issue","期"),
 ("pages","Pages / article number","页码 / 文章号"),("doi","DOI","DOI"),("url","URL","链接"),
 ("kind","RIS type","RIS 类型"),("publisher","Publisher","出版者"),("language","Language","语种"),
 ("accession","Accession number","收录号"),("keywords","Keywords (separate with semicolon)","关键词（分号分隔）"),
 ("abstract","Abstract","摘要"),("notes","Reading notes","阅读笔记"),("attachment","Local PDF path","本地 PDF 路径")]

class Window(Gtk.ApplicationWindow):
    def __init__(self,app,lib):
        super().__init__(application=app,title="LocalCite")
        self.lib=lib;self.current_group=None;self.active_id=None;self.edit_fields={};self.refreshing=False
        self.sort_key="year";self.sort_reverse=True;self.compact=True
        self.set_default_size(1440,860);self.set_size_request(1000,580)
        self.connect("close-request",self.on_close)
        root=box(space=0);self.set_child(root)
        header=Gtk.HeaderBar();self.set_titlebar(header)
        brand=Gtk.Label(label="LocalCite");brand.add_css_class("title-3");header.set_title_widget(brand)
        header.pack_start(button(tr("Import","导入"),self.import_files,"suggested-action"))
        header.pack_start(button(tr("New reference","新建文献"),self.new_reference))
        header.pack_end(button(tr("Export","导出"),self.export))
        header.pack_end(button(tr("Backup","备份"),self.backup))
        root.append(self.build_menubar(app))
        main=Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        main.set_wide_handle(True);main.set_position(210);main.set_vexpand(True);root.append(main)
        side=margin(box(),12);side.set_size_request(180,-1)
        side.append(label(tr("Library","文献库"),"title-3"))
        self.group_list=Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE);self.group_list.add_css_class("navigation-sidebar")
        self.group_list.connect("row-selected",self.group_selected);side.append(scroll(self.group_list))
        bar=box(Gtk.Orientation.HORIZONTAL,4)
        bar.append(button("+",self.new_group));bar.append(button(tr("Rename","重命名"),self.rename_group));bar.append(button("−",self.delete_group));side.append(bar)
        side.append(label(tr("Database is stored locally","数据仅保存在本机"),"dim-label"))
        main.set_start_child(side);main.set_resize_start_child(False);main.set_shrink_start_child(False)
        detail_pane=Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL);detail_pane.set_position(730);detail_pane.set_wide_handle(True)
        main.set_end_child(detail_pane)
        center=margin(box(),12);center.set_size_request(475,-1)
        self.search=Gtk.SearchEntry(placeholder_text=tr("Search title, author, DOI, keyword…","检索题名、作者、DOI、关键词…"))
        self.search.connect("search-changed", lambda *_:self.refresh());center.append(self.search)
        row=box(Gtk.Orientation.HORIZONTAL,6)
        self.count=label("");self.count.set_hexpand(True);row.append(self.count)
        self.select_all=button(tr("Select all","全选"),self.select_everything);row.append(self.select_all)
        self.view_mode=Gtk.DropDown.new_from_strings([tr("Table","表格"),tr("Cards","卡片")]);self.view_mode.connect("notify::selected",self.toggle_view);row.append(self.view_mode);center.append(row)
        self.column_header=box(Gtk.Orientation.HORIZONTAL,0);self.column_header.add_css_class("toolbar")
        self.column_groups={k:Gtk.SizeGroup.new(Gtk.SizeGroupMode.HORIZONTAL) for k in ("authors","year","journal")};self.column_cells=[]
        for key,en,zh,width in [("authors","Author","作者",116),("year","Year","年份",58),("title","Title","题名",-1),("journal","Source","期刊 / 来源",152)]:
            h=button(tr(en,zh),lambda _,k=key:self.change_sort(k),"flat");h.set_size_request(width,-1);h.set_hexpand(key=="title");self.column_header.append(h)
            if key in self.column_groups:self.column_groups[key].add_widget(h)
        center.append(self.column_header)
        self.refs=Gtk.ListBox(selection_mode=Gtk.SelectionMode.MULTIPLE);self.refs.add_css_class("boxed-list");self.refs.add_css_class("data-table")
        self.refs.connect("selected-rows-changed",self.selection_changed)
        center.append(scroll(self.refs))
        ops=box(Gtk.Orientation.HORIZONTAL,5)
        ops.append(button(tr("Add to group","加入分组"),self.assign_group))
        ops.append(button(tr("Remove from group","移出分组"),self.remove_group_members))
        ops.append(button(tr("Delete","删除"),self.delete_refs,"destructive-action"))
        center.append(ops);detail_pane.set_start_child(center)
        detail=margin(box(),12);detail.set_size_request(330,-1)
        self.detail_title=label(tr("Reference details","文献详情"),"title-3");self.detail_title.set_wrap(True);detail.append(self.detail_title)
        stack=Gtk.Stack();stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE);stack.set_vexpand(True)
        view=Gtk.StackSwitcher(stack=stack);detail.append(view);detail.append(stack)
        info=box(space=8);self.form=Gtk.Grid(column_spacing=10,row_spacing=8);self.form.set_hexpand(True)
        for i,(key,en,zh) in enumerate(FIELD_LABELS):
            l=label(tr(en,zh));l.set_wrap(True);l.set_valign(Gtk.Align.START);self.form.attach(l,0,i,1,1)
            if key in {"abstract","notes","authors"}:
                w=Gtk.TextView();w.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
                w.set_size_request(-1,80 if key=="authors" else 120);w.add_css_class("card")
            else:w=Gtk.Entry();w.set_hexpand(True)
            self.edit_fields[key]=w;self.form.attach(w,1,i,1,1)
        info.append(self.form)
        stack.add_titled(scroll(info),"meta",tr("Metadata","题录"))
        preview=box(space=10)
        self.style=Gtk.DropDown.new_from_strings(["GB/T 7714 (numeric)","Vancouver"])
        self.style.connect("notify::selected",lambda *_:self.update_preview());preview.append(self.style)
        self.preview=Gtk.TextView(editable=False,wrap_mode=Gtk.WrapMode.WORD_CHAR);self.preview.set_cursor_visible(False)
        preview.append(scroll(self.preview))
        preview.append(button(tr("Copy bibliography","复制参考文献"),self.copy_bibliography))
        preview.append(button(tr("Copy numbered citation","复制编号引文"),self.copy_citation))
        preview.append(label(tr("Plain text, not live word-processor fields.","纯文本引用，不是文字处理器动态域。"),"dim-label"))
        stack.add_titled(preview,"cite",tr("Cite","引用"))
        records=box(space=7)
        self.sources=Gtk.TextView(editable=False,wrap_mode=Gtk.WrapMode.WORD_CHAR);self.sources.set_cursor_visible(False)
        records.append(scroll(self.sources));stack.add_titled(records,"source",tr("Provenance","来源"))
        actions=box(Gtk.Orientation.HORIZONTAL,5)
        self.save_btn=button(tr("Save","保存"),self.save,"suggested-action");actions.append(self.save_btn)
        actions.append(button(tr("Attach PDF","关联 PDF"),self.attach_pdf));actions.append(button(tr("Open PDF","打开 PDF"),self.open_pdf))
        detail.append(actions);detail_pane.set_end_child(detail)
        self.status=label(tr("Ready","就绪"),"dim-label");self.status.set_wrap(True)
        statusbar=margin(self.status,8);root.append(statusbar)
        self.refresh_groups();self.refresh()
    def build_menubar(self,app):
        root=Gio.Menu()
        sections=[
          (tr("File","文件"),[("import",tr("Import references…","导入文献…"),self.import_files,"<Control>i"),
             ("new-reference",tr("New reference…","新建文献…"),self.new_reference,"<Control>n"),
             ("export",tr("Export references…","导出文献…"),self.export,"<Control>e"),
             ("backup",tr("Back up library…","备份文献库…"),self.backup,None),
             ("quit",tr("Close window","关闭窗口"),lambda *_:self.close(),"<Control>q")]),
          (tr("References","文献"),[("save",tr("Save changes","保存修改"),self.save,"<Control>s"),
             ("select-all",tr("Select all references","全选文献"),self.select_everything,"<Control><Shift>a"),
             ("attach-pdf",tr("Attach local PDF…","关联本地 PDF…"),self.attach_pdf,None),
             ("open-pdf",tr("Open attached PDF","打开关联 PDF"),self.open_pdf,None),
             ("delete-refs",tr("Delete selected references…","删除所选文献…"),self.delete_refs,None)]),
          (tr("Groups","分组"),[("new-group",tr("Create group…","新建分组…"),self.new_group,None),
             ("rename-group",tr("Rename group…","重命名分组…"),self.rename_group,None),
             ("assign-group",tr("Add to group…","加入分组…"),self.assign_group,None),
             ("remove-group",tr("Remove from group","移出分组"),self.remove_group_members,None)]),
          (tr("Citations","引文"),[("copy-bib",tr("Copy bibliography","复制参考文献"),self.copy_bibliography,None),
             ("copy-cite",tr("Copy numbered citation","复制编号引文"),self.copy_citation,None)]),
          (tr("Help","帮助"),[("about",tr("About LocalCite","关于 LocalCite"),self.about,None)])]
        for name,actions in sections:
            menu=Gio.Menu()
            for key,title,handler,accel in actions:
                a=Gio.SimpleAction.new(key,None);a.connect("activate",handler);self.add_action(a)
                menu.append(title,"win."+key)
                if accel:app.set_accels_for_action("win."+key,[accel])
            root.append_submenu(name,menu)
        return Gtk.PopoverMenuBar.new_from_model(root)
    def about(self,*_):
        d=Gtk.AboutDialog(transient_for=self,modal=True,program_name="LocalCite",version=__version__,
                         comments=tr("Independent offline Linux reference manager","独立的 Linux 离线文献管理器"),
                         website="https://github.com/LIghtJUNction/localcite",license_type=Gtk.License.MIT_X11)
        d.present()
    def toggle_view(self,*_):
        self.compact=self.view_mode.get_selected()==0
        self.column_header.set_visible(self.compact)
        self.refresh()
    def change_sort(self,key):
        self.sort_reverse=(not self.sort_reverse) if self.sort_key==key else key=="year"
        self.sort_key=key;self.refresh()
    def table_cell(self,value,width,flex=False,key="title"):
        l=label(value);l.set_wrap(True);l.set_wrap_mode(Pango.WrapMode.WORD_CHAR);l.set_lines(2);l.set_ellipsize(Pango.EllipsizeMode.END)
        l.set_tooltip_text(value);l.set_size_request(width,-1);l.set_hexpand(flex);l.set_margin_start(5);l.set_margin_end(5)
        l.set_max_width_chars({"authors":12,"year":6,"journal":19,"title":35}[key])
        if key in self.column_groups:
            self.column_groups[key].add_widget(l);self.column_cells.append((key,l))
        l.set_margin_top(5);l.set_margin_bottom(5)
        return l
    def on_close(self,*_): self.lib.close();return False
    def say(self,text):self.status.set_text(text)
    def fail(self,ex):
        self.say(str(ex))
        d=Gtk.AlertDialog(message=tr("Operation could not be completed","操作未完成"),detail=str(ex),buttons=[tr("OK","确定")])
        d.show(self)
    def selected_ids(self):return [r.ref_id for r in self.refs.get_selected_rows()]
    def current_refs(self):
        ids=self.selected_ids()
        if ids:return [self.lib.get(i) for i in ids]
        refs=[];row=self.refs.get_first_child()
        while row is not None:
            refs.append(self.lib.get(row.ref_id));row=row.get_next_sibling()
        return refs
    def refresh_groups(self):
        prior=self.current_group;self.refreshing=True
        while (child:=self.group_list.get_first_child()) is not None:self.group_list.remove(child)
        all_row=Gtk.ListBoxRow();all_row.group_id=None
        all_row.set_child(margin(label(f'{tr("All references","全部文献")}  ·  {len(self.lib.find())}'),8));self.group_list.append(all_row);selected=all_row
        for g in self.lib.groups():
            r=Gtk.ListBoxRow();r.group_id=g["id"];group_label=label(f'{g["name"]}  ·  {g["count"]}');group_label.set_wrap(True);r.set_child(margin(group_label,8));self.group_list.append(r)
            if g["id"]==prior:selected=r
        self.current_group=selected.group_id;self.group_list.select_row(selected);self.refreshing=False
    def group_selected(self,_,row):
        if self.refreshing:return
        self.current_group=row.group_id if row else None;self.active_id=None;self.refresh()
    def refresh(self):
        selected=set(self.selected_ids());self.refreshing=True
        for key,cell in self.column_cells:self.column_groups[key].remove_widget(cell)
        self.column_cells.clear()
        while (child:=self.refs.get_first_child()) is not None:self.refs.remove(child)
        data=self.lib.find(self.search.get_text(),self.current_group)
        def key(r):
            val=getattr(r,self.sort_key)
            if isinstance(val,list):val=val[0] if val else ""
            return (str(val).casefold(),r.title.casefold())
        data.sort(key=key,reverse=self.sort_reverse)
        rows=[]
        for r in data:
            row=Gtk.ListBoxRow();row.ref_id=r.id
            if self.compact:
                v=box(Gtk.Orientation.HORIZONTAL,0)
                author=r.authors[0]+(" et al." if len(r.authors)>1 else "") if r.authors else "—"
                for keyname,value,width,flex in [("authors",author,106,False),("year",r.year or "—",48,False),("title",r.title,-1,True),("journal",r.journal or "—",142,False)]:
                    v.append(self.table_cell(value,width,flex,keyname))
                row.set_tooltip_text(r.title+"\n"+r.doi if r.doi else r.title)
            else:
                v=margin(box(space=3),10)
                t=label(r.title);t.set_wrap(True);t.set_max_width_chars(72);t.add_css_class("heading");v.append(t)
                subtitle=" · ".join(x for x in [", ".join(r.authors[:2])+(" et al." if len(r.authors)>2 else ""),r.year,r.journal] if x)
                l=label(subtitle or tr("No author information","无作者信息"),"caption");l.set_wrap(True);l.set_max_width_chars(72);v.append(l)
                if r.doi:
                    doi=label(r.doi,"caption");doi.set_ellipsize(Pango.EllipsizeMode.END);v.append(doi)
            row.set_child(v);self.refs.append(row);rows.append(row)
            if r.id in selected:self.refs.select_row(row)
        if not self.refs.get_selected_rows() and rows:self.refs.select_row(rows[0])
        self.refreshing=False;self.count.set_text(f'{len(data)} {tr("references","条文献")}')
        self.selection_changed()
    def get_val(self,key):
        w=self.edit_fields[key]
        if isinstance(w,Gtk.TextView):
            buf=w.get_buffer();return buf.get_text(*buf.get_bounds(),True)
        return w.get_text()
    def set_val(self,key,value):
        w=self.edit_fields[key]
        if isinstance(value,list):value="\n".join(value) if key=="authors" else "; ".join(value)
        if isinstance(w,Gtk.TextView):w.get_buffer().set_text(value or "")
        else:w.set_text(value or "")
    def selection_changed(self,*_):
        if self.refreshing:return
        ids=self.selected_ids();self.active_id=ids[0] if len(ids)==1 else None
        ref=self.lib.get(self.active_id) if self.active_id is not None else Reference("")
        for key in self.edit_fields:self.set_val(key,getattr(ref,key))
        for w in self.edit_fields.values():w.set_sensitive(self.active_id is not None)
        self.save_btn.set_sensitive(self.active_id is not None)
        if self.active_id is not None:
            provenance=self.lib.provenance(self.active_id)
            self.sources.get_buffer().set_text("\n\n".join(f'{p["source"] or tr("Imported","导入")}\n{p["filename"]}\n{p["imported"]}' for p in provenance) or tr("No recorded import source.","无导入来源记录。"))
        else:self.sources.get_buffer().set_text("")
        self.update_preview()
    def select_everything(self,*_):self.refs.select_all()
    def update_preview(self):
        refs=self.current_refs();self.preview.get_buffer().set_text(bibliography(refs,"gbt" if self.style.get_selected()==0 else "vancouver"))
    def clip(self,text):self.get_display().get_clipboard().set(text);self.say(tr("Copied to clipboard","已复制到剪贴板"))
    def copy_bibliography(self,*_):self.clip(self.preview.get_buffer().get_text(*self.preview.get_buffer().get_bounds(),True))
    def copy_citation(self,*_):
        n=len(self.current_refs())
        if n:self.clip(citation(range(1,n+1),True))
    def ask_text(self,title,hint,callback,default=""):
        d=Gtk.Dialog(title=title,transient_for=self,modal=True)
        d.add_button(tr("Cancel","取消"),Gtk.ResponseType.CANCEL);d.add_button(tr("OK","确定"),Gtk.ResponseType.OK)
        b=margin(box(),16);b.append(label(hint));e=Gtk.Entry(text=default);e.set_activates_default(True);b.append(e);d.get_content_area().append(b)
        d.set_default_response(Gtk.ResponseType.OK)
        def done(dialog,response):
            val=e.get_text();dialog.destroy()
            if response==Gtk.ResponseType.OK:
                try:callback(val)
                except Exception as ex:self.fail(ex)
        d.connect("response",done);d.present();e.grab_focus()
    def confirm(self,title,detail,callback):
        d=Gtk.AlertDialog(message=title,detail=detail,buttons=[tr("Cancel","取消"),tr("Continue","继续")],cancel_button=0,default_button=0)
        def done(obj,res):
            try:
                if obj.choose_finish(res)==1:callback()
            except GLib.Error:pass
            except Exception as ex:self.fail(ex)
        d.choose(self,None,done)
    def new_group(self,*_):
        def create(name):self.current_group=self.lib.group(name);self.refresh_groups();self.refresh()
        self.ask_text(tr("New group","新建分组"),tr("Group name","分组名称"),create)
    def rename_group(self,*_):
        gid=self.current_group
        if gid is None:return
        old=next(g["name"] for g in self.lib.groups() if g["id"]==gid)
        def rename(name):self.lib.rename_group(gid,name);self.refresh_groups()
        self.ask_text(tr("Rename group","重命名分组"),tr("New name","新名称"),rename,old)
    def delete_group(self,*_):
        gid=self.current_group
        if gid is None:return
        def delete():self.lib.delete_group(gid);self.current_group=None;self.refresh_groups();self.refresh()
        self.confirm(tr("Delete group?","删除分组？"),tr("References remain in the library.","文献仍保留在文献库中。"),delete)
    def assign_group(self,*_):
        ids=self.selected_ids()
        if not ids:return
        def assign(name):
            gid=self.lib.group(name);self.lib.add_to_group(gid,ids);self.refresh_groups();self.say(tr("Added to group","已加入分组"))
        default=next((g["name"] for g in self.lib.groups() if g["id"]==self.current_group),"")
        self.ask_text(tr("Add selected references to group","将选中文献加入分组"),tr("Existing or new group name","已有或新建分组名称"),assign,default)
    def remove_group_members(self,*_):
        ids=self.selected_ids()
        if self.current_group is not None and ids:self.lib.remove_from_group(self.current_group,ids);self.refresh_groups();self.refresh()
    def delete_refs(self,*_):
        ids=self.selected_ids()
        if not ids:return
        def delete():self.lib.delete(ids);self.refresh_groups();self.refresh()
        self.confirm(tr("Delete references permanently?","永久删除所选文献？"),tr("This also removes group memberships. Attached files are not deleted.","同时移除分组关联，但不会删除关联的 PDF 文件。"),delete)
    def new_reference(self,*_):
        def create(title):
            r=Reference(title)
            if not r.title:raise ValueError(tr("Title is required","题名不能为空"))
            _,_,ids=self.lib.import_refs([r],"Manual","",self.current_group);self.refresh_groups();self.search.set_text("");self.refresh()
            child=self.refs.get_first_child()
            while child:
                if child.ref_id==ids[0]:self.refs.unselect_all();self.refs.select_row(child);break
                child=child.get_next_sibling()
        self.ask_text(tr("New reference","新建文献"),tr("Title","题名"),create)
    def save(self,*_):
        if self.active_id is None:return
        try:
            data={key:self.get_val(key).strip() for key in self.edit_fields}
            for key in ("authors","keywords"):data[key]=[x.strip() for x in data[key].replace("；",";").replace("\n",";").split(";") if x.strip()]
            self.lib.update(Reference(id=self.active_id,**data));self.refresh();self.say(tr("Saved","已保存"))
        except Exception as ex:self.fail(ex)
    def import_files(self,*_):
        group=self.current_group
        dialog=Gtk.FileDialog(title=tr("Import RIS / ENW / BibTeX","导入 RIS / ENW / BibTeX"))
        f=Gtk.FileFilter();f.set_name("RIS / ENW / BibTeX");[f.add_pattern(p) for p in ("*.ris","*.RIS","*.enw","*.ENW","*.bib","*.bibtex","*.txt")]
        filters=Gio.ListStore.new(Gtk.FileFilter);filters.append(f);allf=Gtk.FileFilter();allf.set_name(tr("All files","所有文件"));allf.add_pattern("*");filters.append(allf);dialog.set_filters(filters)
        def picked(d,res):
            try:
                files=d.open_multiple_finish(res);paths=[Path(files.get_item(i).get_path()) for i in range(files.get_n_items())]
            except GLib.Error:return
            except Exception as ex:self.fail(ex);return
            def imported(source):
                added=dupes=0;errors=[]
                for p in paths:
                    try:
                        a,b,_=self.lib.import_refs(load(p),source or "Imported",p.name,group);added+=a;dupes+=b
                    except Exception as ex:errors.append(f"{p.name}: {ex}")
                self.refresh_groups();self.refresh()
                self.say(f"{tr('Imported','新增')} {added} · {tr('Duplicates','重复')} {dupes}"+(" · "+f"{len(errors)} {tr('errors','失败')}" if errors else ""))
                if errors:self.fail("\n".join(errors))
            self.ask_text(tr("Import source","导入来源"),tr("Database/platform name, e.g. CNKI, Web of Science (optional)","数据库或平台名称，例如知网、Web of Science（可选）"),imported)
        dialog.open_multiple(self,None,picked)
    def destination(self,title,name,callback):
        dialog=Gtk.FileDialog(title=title,initial_name=name)
        def picked(d,res):
            try:
                file=d.save_finish(res);path=file.get_path()
                if not path:raise ValueError(tr("Choose a local path","请选择本地路径"))
                callback(Path(path))
            except GLib.Error:pass
            except Exception as ex:self.fail(ex)
        dialog.save(self,None,picked)
    def export(self,*_):
        refs=self.current_refs()
        if not refs:self.say(tr("No references to export","没有可导出的文献"));return
        d=Gtk.Dialog(title=tr("Export references","导出文献"),transient_for=self,modal=True)
        d.add_button(tr("Cancel","取消"),Gtk.ResponseType.CANCEL);d.add_button(tr("Export","导出"),Gtk.ResponseType.OK)
        b=margin(box(),16);b.append(label(f'{len(refs)} {tr("references selected or visible","条选中或可见文献")}'))
        opts=["RIS (.ris)","EndNote tagged (.enw)","BibTeX (.bib)","GB/T bibliography (.txt)","Vancouver bibliography (.txt)"]
        dropdown=Gtk.DropDown.new_from_strings(opts);b.append(dropdown);d.get_content_area().append(b)
        def done(dialog,response):
            idx=dropdown.get_selected();dialog.destroy()
            if response!=Gtk.ResponseType.OK:return
            fn=[ris,enw,bibtex,lambda r:bibliography(r,"gbt"),lambda r:bibliography(r,"vancouver")][idx]
            ext=["ris","enw","bib","txt","txt"][idx]
            def write(path):
                with path.open("x",encoding="utf-8") as f:f.write(fn(refs))
                self.say(f'{tr("Exported","已导出")} {len(refs)}: {path.name}')
            self.destination(tr("Save export","保存导出"),f"localcite-references.{ext}",write)
        d.connect("response",done);d.present()
    def backup(self,*_):
        def save(path):self.lib.backup(path);self.say(f'{tr("Backup saved","备份已保存")}: {path.name}')
        self.destination(tr("Backup library","备份文献库"),"localcite-backup.sqlite3",save)
    def attach_pdf(self,*_):
        if self.active_id is None:return
        rid=self.active_id;dialog=Gtk.FileDialog(title=tr("Attach local PDF","关联本地 PDF"))
        f=Gtk.FileFilter();f.set_name("PDF");f.add_pattern("*.pdf");f.add_pattern("*.PDF")
        filters=Gio.ListStore.new(Gtk.FileFilter);filters.append(f);dialog.set_filters(filters)
        def picked(d,res):
            try:
                path=d.open_finish(res).get_path();r=self.lib.get(rid);r.attachment=path;self.lib.update(r);self.refresh()
            except GLib.Error:pass
            except Exception as ex:self.fail(ex)
        dialog.open(self,None,picked)
    def open_pdf(self,*_):
        if self.active_id is None:return
        path=Path(self.get_val("attachment")).expanduser()
        if not path.is_file():self.say(tr("PDF file not found","未找到本地 PDF"));return
        try:Gio.AppInfo.launch_default_for_uri(path.resolve().as_uri(),None)
        except Exception as ex:self.fail(ex)

class App(Gtk.Application):
    def __init__(self,path):
        super().__init__(application_id="io.github.lightjunction.LocalCite",flags=Gio.ApplicationFlags.NON_UNIQUE);self.path=path
    def do_activate(self):
        if self.get_active_window():self.get_active_window().present();return
        win=Window(self,Library(self.path));win.present()

def main(path=None):
    # Console-script invocation accepts an optional --library via the CLI; GUI default is XDG data.
    return App(path).run([])
if __name__=="__main__":raise SystemExit(main())
