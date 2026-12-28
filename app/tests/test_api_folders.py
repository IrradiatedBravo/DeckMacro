"""Headless API browser model and interaction tests (no Tk display needed)."""
import tkinter as tk
from types import SimpleNamespace
import unittest

from deckmacro_studio_catalog import api_folders, BASIC_NAMES, BASICS_FOLDER, BY_NAME, search, API_FOLDER_HELP
from deckmacro_studio import Studio, BRAVO_HEADING, api_folder_detail_text

class FakeTree:
    def __init__(self):
        self.nodes={};self.selected=();self.focused=None
    def get_children(self,parent=''):
        return tuple(i for i,n in self.nodes.items() if n['parent']==parent)
    def item(self,iid,option=None,**kwargs):
        self.nodes[iid].update(kwargs)
        return self.nodes[iid][option] if option else dict(self.nodes[iid])
    def insert(self,parent,index,*,iid,text,open=False,tags=()):
        self.nodes[iid]=dict(parent=parent,text=text,open=open,tags=tags)
    def delete(self,*items):
        for i in items:
            self.delete(*self.get_children(i));self.nodes.pop(i,None)
        self.selected=tuple(i for i in self.selected if i in self.nodes)
    def exists(self,iid):return iid in self.nodes
    def selection(self):return self.selected
    def selection_set(self,iid):self.selected=(iid,)
    def focus(self,iid):self.focused=iid
    def see(self,iid):pass
    def identify_row(self,y):return y

class FolderTests(unittest.TestCase):
    def test_every_command_in_one_primary_folder_and_basics_shortcuts(self):
        folders=api_folders()
        self.assertEqual(folders[0][0],BASICS_FOLDER)
        self.assertEqual(tuple(e.name for e in folders[0][1]),BASIC_NAMES)
        canonical=[e for _,entries in folders[1:] for e in entries]
        self.assertEqual(len(canonical),66)
        self.assertEqual({e.name for e in canonical},set(BY_NAME))
        self.assertEqual(len({e.name for e in canonical}),len(canonical))
        self.assertTrue(all(e is BY_NAME[e.name] for e in canonical))
    def test_every_folder_has_a_helpful_overview_and_bravo_explanation(self):
        self.assertEqual(set(API_FOLDER_HELP),{label for label,_ in api_folders()})
        for folder,overview in API_FOLDER_HELP.items():
            with self.subTest(folder=folder):
                self.assertGreater(len(overview.description.split()),15)
                self.assertGreater(len(overview.bravo.split()),10)
                text=api_folder_detail_text(folder)
                self.assertTrue(text.startswith(folder+"\n\n"))
                self.assertIn(overview.description,text)
                self.assertIn(BRAVO_HEADING,text)
                self.assertTrue(text.endswith(overview.bravo))

    def test_search_filters_without_duplicates_and_special_folder(self):
        self.assertEqual([e.name for _,es in api_folders('the basics') for e in es],list(BASIC_NAMES))
        self.assertEqual([e.name for _,es in api_folders('basics click') for e in es],['click'])
        self.assertEqual(api_folders('meaningless-non-command-abc123'),[])
        result=[e.name for _,es in api_folders('keyboard chord') for e in es]
        self.assertEqual(set(result),{e.name for e in search('keyboard chord')})
        self.assertEqual(len(result),len(set(result)))
        self.assertEqual({e.name for _,es in api_folders('timers & events') for e in es},
                         {'set_timer','cancel_timer','list_timers','poll_events'})
    def test_tree_initial_state_selection_search_restore_and_activation(self):
        studio=Studio.__new__(Studio)
        studio.api_list=FakeTree()
        studio.api_nodes={};studio.api_folder_labels={}
        studio.api_search_active=False
        studio.api_saved_open=set();studio.api_saved_selection=None
        value=['']
        studio.query=SimpleNamespace(get=lambda:value[0])
        states=[];details=[];inserted=[]
        studio.api_insert_button=SimpleNamespace(configure=lambda **kw:states.append(kw['state']))
        studio.detail=details.append
        studio.insert_text=inserted.append
        studio.update_api()
        tree=studio.api_list
        roots=tree.get_children()
        self.assertEqual(len(roots),9)
        self.assertTrue(all(not tree.item(i,'open') for i in roots))
        self.assertEqual(states[-1],'disabled')
        parent='folder:'+BASICS_FOLDER
        tree.selection_set(parent)
        studio.show_api()
        self.assertEqual(states[-1],'disabled')
        self.assertEqual(details[-1],api_folder_detail_text(BASICS_FOLDER))
        for root in roots:
            tree.selection_set(root)
            studio.show_api()
            self.assertEqual(states[-1],'disabled')
            self.assertEqual(details[-1],api_folder_detail_text(studio.api_folder_labels[root]))
            studio.insert_api()
        self.assertEqual(inserted,[])
        tree.selection_set(parent);studio.show_api()
        studio.activate_api(SimpleNamespace(type=tk.EventType.KeyPress))
        self.assertTrue(tree.item(parent,'open'))
        leaf=parent+'/press'
        tree.selection_set(leaf);studio.show_api()
        self.assertEqual(states[-1],'normal')
        self.assertIn(BRAVO_HEADING,details[-1])
        studio.activate_api(SimpleNamespace(type=tk.EventType.ButtonPress,y=leaf))
        self.assertEqual(inserted,[BY_NAME['press'].example])
        value[0]='Modules & Macros';studio.update_api()
        self.assertEqual(tree.selection(),('folder:Modules & Macros',))
        self.assertEqual(states[-1],'disabled')
        self.assertIn(BRAVO_HEADING,details[-1])
        self.assertIn(API_FOLDER_HELP['Modules & Macros'].description,details[-1])
        value[0]='controller_axis';studio.update_api()
        self.assertEqual(studio.selected_api().name,'controller_axis')
        self.assertTrue(all(tree.item(i,'open') for i in tree.get_children()))
        value[0]='nonexistent123';studio.update_api()
        self.assertEqual(states[-1],'disabled')
        self.assertIn('No matching',details[-1])
        value[0]='';studio.update_api()
        self.assertTrue(tree.item(parent,'open'))
        self.assertEqual(tree.selection(),(leaf,))
        self.assertEqual(studio.selected_api().name,'press')

if __name__=='__main__':unittest.main()
