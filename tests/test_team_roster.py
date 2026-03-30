from scraper.team_roster import (
    extract_player_names_from_team_html,
    is_team_roster_url,
)


def test_is_team_roster_url():
    assert is_team_roster_url(
        "https://cricclubs.com/CPhx/viewTeam.do?teamId=1145&league=41&clubId=10762"
    )
    assert not is_team_roster_url("https://cricclubs.com/CPhx/fixtures.do?clubId=1")


def test_view_profile_link_uses_open_video_js_sibling():
    html = """
    <html><body><div>
    <a href="/CPhx/viewPlayer.do?playerId=99&clubId=1">View Profile</a>
    <a style="display:none" href="javascript:openVideoHTMLvs('99','bt','Zeta Nine')">x</a>
    </div></body></html>
    """
    page = "https://cricclubs.com/CPhx/viewTeam.do?teamId=1&clubId=1"
    names = extract_player_names_from_team_html(html, page)
    assert names == ["Zeta Nine"]


def test_view_team_datatable_maps_player_id_to_name():
    """Real CricClubs viewTeam layout: DataTable has playerId + name columns."""
    html = """
    <html><body><table><tbody>
    <tr role="row"><td class="sorting_1">111</td><td>Alpha One</td><td>League</td><td>Team</td><td>0</td></tr>
    <tr role="row"><td>222</td><td>Beta Two</td><td>League</td><td>Team</td><td>1</td></tr>
    </tbody></table>
    <a href="/CPhx/viewPlayer.do?playerId=111&clubId=1" class="btn btn-team">View Profile</a>
    <a href="/CPhx/viewPlayer.do?playerId=222&clubId=1" class="btn btn-team">View Profile</a>
    </body></html>
    """
    page = "https://cricclubs.com/CPhx/viewTeam.do?teamId=1&clubId=1"
    names = extract_player_names_from_team_html(html, page)
    assert names == ["Alpha One", "Beta Two"]


def test_view_team_card_uses_h4_when_no_table():
    html = """
    <html><body><div class="team-player-text text-center">
    <h4>Gamma Three<img alt="Verified" src="x.png"></h4>
    <h5>All Rounder</h5>
    <a href="/CPhx/viewPlayer.do?playerId=333&clubId=1" class="btn btn-team">View Profile</a>
    </div></body></html>
    """
    page = "https://cricclubs.com/CPhx/viewTeam.do?teamId=1&clubId=1"
    names = extract_player_names_from_team_html(html, page)
    assert names == ["Gamma Three"]


def test_view_profile_link_uses_bold_in_same_row():
    html = """
    <html><body><table><tr>
    <td><b>Row Name</b></td>
    <td><a href="/CPhx/viewPlayer.do?playerId=7&clubId=1">View Profile</a></td>
    </tr></table></body></html>
    """
    page = "https://cricclubs.com/CPhx/viewTeam.do?teamId=1&clubId=1"
    names = extract_player_names_from_team_html(html, page)
    assert names == ["Row Name"]


def test_extract_names_order_and_dedupe_by_player_id():
    html = """
    <html><body>
    <a href="/CPhx/viewPlayer.do?playerId=111&clubId=1"><b>Alpha One</b></a>
    <a href="/CPhx/viewPlayer.do?playerId=222&clubId=1"><b>Beta Two</b></a>
    <a href="/CPhx/viewPlayer.do?playerId=111&clubId=1"><b>Alpha Dup</b></a>
    <a href="/CPhx/viewPlayer.do?playerId=333&clubId=1">No bold name</a>
    </body></html>
    """
    page = "https://cricclubs.com/CPhx/viewTeam.do?teamId=1&clubId=1"
    names = extract_player_names_from_team_html(html, page)
    assert names == ["Alpha One", "Beta Two", "No bold name"]
