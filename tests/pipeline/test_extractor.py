"""The section extractor on markup found across the whole book, not just §12.2."""

from core.pipeline.extract import _extractor

CNXML = b"""<document xmlns="http://cnx.rice.edu/cnxml" xmlns:md="http://cnx.rice.edu/mdml"><title>The Cell Cycle</title>
  <metadata><md:content-id>m1</md:content-id><md:abstract><list><item>Describe the cell cycle</item></list></md:abstract></metadata>
  <content>
    <para id="p1">Interphase comes first. See <link target-id="f1"/>, <link document="m99" target-id="x9">another module</link>,
      <link target-id="gone"/>, and <link url="https://openstax.org">the book</link>.</para>
    <figure id="f1"><media id="m-1" alt="cells"><image src="a.jpg"/></media><caption>Phases.</caption></figure>
    <note id="n1" class="career "><label/><title>Oncologist</title><para id="p2">Doctors study the cycle.</para></note>
    <section id="s1"><para id="p3">A section with no title.</para></section>
  </content>
  <glossary><definition id="g1"><term>G<sub>0 </sub>phase</term><meaning>not preparing to divide</meaning></definition></glossary></document>"""


def test_whole_book_markup():
    out = _extractor().extract(CNXML, "10.2", "Cell Reproduction", {})
    by_id = {p["id"]: p for p in out["passages"]}
    assert by_id["p1"]["refs"] == ["f1", "m99#x9", "https://openstax.org"]  # other modules are external refs
    assert out["dangling_refs"] == [{"passage": "p1", "ref": "gone"}]  # broken links in the source are dropped and reported
    assert by_id["p2"]["note"]["title"] == "Oncologist"  # the empty <label/> is skipped
    assert out["headings"][0] == {"id": "s1", "title": "", "level": 1, "parent_id": None, "role": "body"}
    assert by_id["p3"]["heading_path"] == [""]
    assert by_id["g1"]["text"] == "G₀ phase: not preparing to divide"  # subscripts (even with a stray space) stay in glossary terms
