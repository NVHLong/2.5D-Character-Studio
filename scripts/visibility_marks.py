"""Review-only local annotations. No hidden joint coordinates are supplied."""
# Each trace gives the hair/cloth boundary (x,y) at a contact, hair on one side.
# Sample only narrow ribbons away from the uncertain contour itself.
TRACES = {
    'cape': [
        ('left',[(160,165),(157,184),(149,206),(137,234),(132,254)]),
        ('right',[(308,190),(315,210),(314,232),(321,262),(337,307),
                  (356,357),(362,420),(376,500),(388,560)]),
        ('left',[(121,316),(112,370),(98,432),(85,493),(68,550)])],
    'crossed':[('left',[(87,166),(74,180),(72,197),(76,219),(77,233)])]
}
# Anchors scope the reviewed event. The same pair may reverse elsewhere.
ORDER = {
    'front': [('hair','face',(174,111))],
    'armor': [('hair','face',(163,59))],
    'cape': [('cloak','hair',(111,379)),('hand','hair',(122,276))],
    'spear': [('hand','weapon',(56,219))],
    'crossed': [('right_forearm','left_forearm',(208,257)),
                ('fingers','right_sleeve',(137,226)),('arm','hair',(72,202))]
}
# Occluded or unreliable observation. No claim of a measurable hidden pivot.
HIDDEN = {
    'cape': ['left_knee','right_knee','left_ankle','right_ankle'],
    'crossed': ['left_wrist','right_wrist']
}
