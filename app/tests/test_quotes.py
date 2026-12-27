"""Headless regression tests for the animated Studio toolbar quotes."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from deckmacro_studio import toolbar_geometry, toolbar_quote_slot, quote_frame, BRAVO_QUOTES, BRAVO_LORE, BRAVO_CHAOS, SCRIPTING_MOTIVATION, toolbar_quote_entries, advance_quote_state, easter_egg_rgb, VIBECODED_EASTER_EGG_TEXT, BravoQuoteTicker, shuffled_quote_cycle


class QuoteTests(unittest.TestCase):
    def test_slots_never_overlap_controls(self):
        titles=[('DeckMacro Studio',190),('Studio',64),('',0)]
        left=[65,72,70,80]
        right=[68,77,65,110]
        for width in range(700,2561):
            _,left_x,right_x,two_rows=toolbar_geometry(width,titles,left,right)
            left_end=left_x+sum(left)+5*(len(left)-1)
            slot=toolbar_quote_slot(width,left_end,right_x,two_rows)
            if slot:
                x,span=slot
                self.assertGreaterEqual(x,left_end+8)
                self.assertGreaterEqual(span,110)
                self.assertLessEqual(x+span,(width if two_rows else right_x)-12)

    def test_tight_layout_hides_quotes(self):
        self.assertIsNone(toolbar_quote_slot(900,538,636,False))
        self.assertEqual(toolbar_quote_slot(900,538,636,True),(546,342))

    def test_short_quote_fades_without_moving(self):
        self.assertEqual(quote_frame(0,350,100),(6,0,False))
        self.assertEqual(quote_frame(1,350,100),(6,1,False))
        self.assertEqual(quote_frame(4.8,350,100),(6,0,True))

    def test_long_quote_scrolls_to_last_character(self):
        # text plus 12px padding overflows a 200px viewport by 112px.
        width,text,speed=200,300,50
        self.assertEqual(quote_frame(1,width,text,speed),(6,1,False))
        x,opacity,done=quote_frame(2.75,width,text,speed)
        self.assertAlmostEqual(x,-44)
        self.assertEqual((opacity,done),(1,False))
        x,opacity,done=quote_frame(4.5,width,text,speed)
        self.assertEqual(x+text,width-6)
        self.assertEqual((opacity,done),(1,False))
        self.assertEqual(quote_frame(6,width,text,speed),(-106,0,True))

    def test_actual_quote_list(self):
        self.assertIn('WE WANT CUSTOMIZABILITY!',BRAVO_QUOTES)
        self.assertTrue(all(q.strip() for q in BRAVO_QUOTES))
        entries=toolbar_quote_entries()
        self.assertEqual(len(BRAVO_CHAOS),20)
        self.assertEqual(len(SCRIPTING_MOTIVATION),10)
        self.assertEqual(len(entries),len(BRAVO_QUOTES)+len(BRAVO_LORE)+len(BRAVO_CHAOS)+len(SCRIPTING_MOTIVATION))
        self.assertEqual(len(set(entries)),len(entries))
        self.assertTrue(all((q,'Bravo') in entries for q in BRAVO_CHAOS))
        self.assertTrue(all((q,'Studio') in entries for q in SCRIPTING_MOTIVATION))
        self.assertEqual(entries[:2],((BRAVO_QUOTES[0],'Bravo'),(BRAVO_LORE[0],'Bravo lore')))
        self.assertTrue(all('sauce' not in q.lower() for q,_ in entries))


    def test_shuffle_preserves_all_quotes_and_changes_order(self):
        quotes=toolbar_quote_entries()
        cycle=shuffled_quote_cycle(quotes,shuffle=lambda arr:arr.reverse())
        self.assertEqual(cycle,quotes[::-1])
        self.assertEqual(set(cycle),set(quotes))
        self.assertEqual(len(cycle),53)
        self.assertEqual(shuffled_quote_cycle((),shuffle=lambda arr:arr.reverse()),())

    def test_shuffle_avoids_cycle_boundary_repeat(self):
        quotes=toolbar_quote_entries()
        cycle=shuffled_quote_cycle(quotes,previous=quotes[-1],shuffle=lambda arr:arr.reverse())
        self.assertNotEqual(cycle[0],quotes[-1])
        self.assertEqual(set(cycle),set(quotes))
        with patch('deckmacro_studio.BRAVO_SHUFFLE_QUOTES',False):
            self.assertEqual(shuffled_quote_cycle(quotes,shuffle=lambda arr:arr.reverse()),quotes)

    def test_reshuffle_once_even_when_easter_egg_occurs_at_boundary(self):
        quotes=(('a','Bravo'),('b','Bravo'),('c','Bravo'))
        t=SimpleNamespace(special=False,index=2,quotes=quotes,viewport=400,text_width=100,
                          started=0,job=None,HEIGHT=24,rainbow_items=[],base_color='#203b4d',
                          quote_color='#a0d7df',text_item=1,coords=Mock(),itemconfigure=Mock(),
                          _start_quote=Mock(),_tick=Mock(),after=Mock(return_value='timer'))
        new_order=(quotes[1],quotes[2],quotes[0])
        with patch('deckmacro_studio.time.monotonic',return_value=100), \
             patch('deckmacro_studio.VIBECODED_EASTER_EGG_ODDS',1), \
             patch('deckmacro_studio.shuffled_quote_cycle',return_value=new_order) as reshuffle:
            BravoQuoteTicker._tick(t)
            self.assertTrue(t.special)
            self.assertEqual(t.index,0)
            self.assertEqual(t.quotes,new_order)
            BravoQuoteTicker._tick(t)
            self.assertFalse(t.special)
            self.assertEqual(t.index,0)
            self.assertEqual(t.quotes,new_order)
            reshuffle.assert_called_once_with(quotes,previous=quotes[-1])

    def test_rare_quote_insert_does_not_skip_regular_quote(self):
        draw=Mock(return_value=0)
        self.assertEqual(advance_quote_state(2,False,53,256,draw),(3,True))
        draw.assert_called_once_with(256)
        draw.reset_mock()
        self.assertEqual(advance_quote_state(3,True,53,256,draw),(3,False))
        draw.assert_not_called()
        self.assertEqual(advance_quote_state(52,False,53,0,draw),(0,False))
        draw.assert_not_called()
        self.assertEqual(advance_quote_state(52,False,53,256,lambda _:255),(0,False))

    def test_rgb_is_spatial_and_animated(self):
        first=easter_egg_rgb(0,0)
        self.assertRegex(first,r'^#[0-9a-f]{6}$')
        self.assertNotEqual(first,easter_egg_rgb(0,5))
        self.assertNotEqual(first,easter_egg_rgb(1,0))

    def test_special_render_uses_separate_coloured_letters_and_clears_them(self):
        font=SimpleNamespace(measure=lambda text:len(text)*8)
        t=SimpleNamespace(special=True,rainbow_items=[],rare_font=font,quote_font=font,
                          text_item=1,HEIGHT=24,base_color='#203b4d',quote_color='#a0d7df',
                          quotes=(('ordinary','Bravo'),),index=0,viewport=400,
                          delete=Mock(),itemconfigure=Mock(),create_text=Mock(side_effect=range(10,100)),
                          coords=Mock(),after=Mock(return_value='timer'))
        t._start_quote=lambda:BravoQuoteTicker._start_quote(t)
        t._tick=lambda:BravoQuoteTicker._tick(t)
        with patch('deckmacro_studio.time.monotonic',return_value=100.0):t._start_quote()
        self.assertEqual(''.join(call.kwargs['text'] for call in t.create_text.call_args_list),
                         VIBECODED_EASTER_EGG_TEXT.replace(' ',''))
        self.assertEqual(len(t.rainbow_items),len(VIBECODED_EASTER_EGG_TEXT.replace(' ','')))
        with patch('deckmacro_studio.time.monotonic',return_value=101.0):t._tick()
        self.assertEqual(t.coords.call_count,len(t.rainbow_items))
        self.assertGreater(len({call.kwargs['fill'] for call in t.itemconfigure.call_args_list if 'fill' in call.kwargs}),1)
        with patch('deckmacro_studio.time.monotonic',return_value=200.0):t._tick()
        self.assertFalse(t.special)
        self.assertEqual(t.rainbow_items,[])
        self.assertEqual(t.index,0)
        t.delete.assert_called_with('easter_egg')


if __name__=='__main__':unittest.main()
