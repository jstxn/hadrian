involved:
- client: requests part, gives dimensions and model file
- middle piece here that takes dimensions and can calculate the layout and predict slides etc.
- generated a recommended visual layout
- give recommended amount and which slides / cradles to use and where to place them according guidelines (protection, weight ,etc)
- sample output:
    - structured json / schema for key/value like:
{
	partId: 123,

	numOfBoxes:

	box1: {...,
	layout: {
		grid: {x: ["a12","x1"...]
	}
}
- we have a pre-set set of slides/cradles that are already available: slide a12: a slide that is 12" long, 4" high with a hole cut at 2" diameter
- each slide has its own id that references is dimensions and type

- this recommendation output can be given to a packing machine or person
- possible to use this layout to show client protection and shipping efforts
- PACK!

---

- client has a part
- they visit our application, this application allows them to enter model + dimensions, our application can take our box size, shape, layout limits, make the user aware.
-