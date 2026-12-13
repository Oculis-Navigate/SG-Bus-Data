from copy import deepcopy
import unittest
from tools.nus_geometry import align, audit, verify


class GeometryTests(unittest.TestCase):
    # Synthetic straight path, middle stop between vertices.
    page = ('<input name="X" value="X" onclick="shuttle_bus_line(this, &quot;X&quot;, '
            '&quot;#abcdef&quot;, &quot;103.75,1.3,103.7515,1.3,103.753,1.3&quot;, 1)">')
    calls = [dict(code=str(i),lat=1.3,lon=x) for i,x in enumerate([103.75,103.7508,103.753])]
    network = {'routes':[{'service':'X','calls':calls}]}

    def test_projection_order_and_binding(self):
        pack = audit(self.page,self.network)
        verify(pack,self.network)
        r = pack['routes']['X']
        self.assertEqual(r['offsetMM'],[0,0,0])
        self.assertAlmostEqual(r['chainMM'][1],88933,delta=20)
        self.assertFalse(r['reversed'])
        self.assertTrue(align(r['pointsE7'],self.calls[::-1])['reversed'])
        stale = deepcopy(pack)
        stale['routes']['X']['chainMM'][1]+=100
        with self.assertRaises(ValueError):
            verify(stale,self.network)
        with self.assertRaises(ValueError):
            verify(pack,dict(self.network,revision=2))

    def test_fail_closed(self):
        for page in [self.page*2,self.page.replace('103.75,','0,'),self.page.replace('103.7515','NaN'),
                     self.page.replace('103.7515','103.75'),self.page.replace('103.7515,1.3,',''),
                     self.page.replace('103.7515','1+2'),self.page.replace('103.7515','')]:
            with self.subTest(page=page),self.assertRaises(ValueError):
                audit(page,self.network)
        points=audit(self.page,self.network)['routes']['X']['pointsE7']
        with self.assertRaises(ValueError):
            align(points,self.calls+[self.calls[0]])
        with self.assertRaises(ValueError):
            align(points+points[-2::-1],self.calls+self.calls[-2::-1])
