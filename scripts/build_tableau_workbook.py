"""Build a Tableau Public workbook for the Ireland rent monitor."""

from __future__ import annotations

import hashlib
import zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd
from tableauhyperapi import (
    Connection,
    CreateMode,
    HyperProcess,
    Inserter,
    SqlType,
    TableDefinition,
    TableName,
    Telemetry,
)

ROOT = Path(__file__).resolve().parents[1]
TABLEAU_DATA = ROOT / "data" / "tableau"
OUT = ROOT / "tableau"
DATA_DIR = OUT / "packaged-data"
EXTRACT_DIR = DATA_DIR / "Extracts"


def object_id(filename: str) -> str:
    digest = hashlib.md5(filename.encode("utf-8")).hexdigest().upper()
    return f"{filename}_{digest}"


def prepare_csvs() -> dict[str, pd.DataFrame]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)

    national = pd.read_csv(TABLEAU_DATA / "national_rent.csv")
    national = national[national["quarter"] >= "2022Q2"][
        ["quarter", "tenancy_type", "standardised_rent_eur", "yoy_pct"]
    ].copy()
    national["standardised_rent_eur"] = national["standardised_rent_eur"].round(2)

    region = pd.read_csv(TABLEAU_DATA / "region_rent.csv")
    region = region[(region["tenancy_type"] == "new") & (region["quarter"] >= "2019Q1")][
        ["quarter", "region", "standardised_rent_eur", "yoy_pct"]
    ].copy()
    region["standardised_rent_eur"] = region["standardised_rent_eur"].round(2)

    county = pd.read_csv(TABLEAU_DATA / "county_latest.csv")
    county = county[
        ["county", "new_rent_eur", "existing_rent_eur", "new_yoy_pct", "new_rent_share"]
    ].copy()
    county["new_rent_eur"] = county["new_rent_eur"].round(2)
    county["existing_rent_eur"] = county["existing_rent_eur"].round(2)
    county["new_rent_share"] = (county["new_rent_share"] * 100).round(1)

    afford = pd.read_csv(TABLEAU_DATA / "national_affordability.csv")
    afford = afford[afford["quarter"] >= "2022Q2"][
        ["quarter", "tenancy_type", "standardised_rent_eur", "monthly_earnings_eur", "rent_share"]
    ].copy()
    afford["standardised_rent_eur"] = afford["standardised_rent_eur"].round(2)
    afford["monthly_earnings_eur"] = afford["monthly_earnings_eur"].round(2)
    afford["rent_share"] = (afford["rent_share"] * 100).round(1)

    frames = {
        "national.csv": national,
        "region.csv": region,
        "county.csv": county,
        "affordability.csv": afford,
    }
    for name, frame in frames.items():
        frame.to_csv(DATA_DIR / name, index=False)
    return frames


def sql_type(datatype: str) -> SqlType:
    if datatype == "integer":
        return SqlType.big_int()
    if datatype == "real":
        return SqlType.double()
    return SqlType.text()


def write_hyper(frame: pd.DataFrame, columns: list[tuple[str, str, int, str, str, str]], hyper_path: Path) -> None:
    if hyper_path.exists():
        hyper_path.unlink()
    table = TableName("Extract", "Extract")
    definition = TableDefinition(
        table,
        [TableDefinition.Column(name, sql_type(datatype)) for name, datatype, *_ in columns],
    )
    with HyperProcess(Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU) as hyper:
        with Connection(hyper.endpoint, str(hyper_path), CreateMode.CREATE_AND_REPLACE) as connection:
            connection.catalog.create_schema("Extract")
            connection.catalog.create_table(definition)
            with Inserter(connection, definition) as inserter:
                for row in frame.itertuples(index=False, name=None):
                    values = []
                    for value, (_name, datatype, *_rest) in zip(row, columns):
                        if pd.isna(value):
                            values.append(None)
                        elif datatype == "integer":
                            values.append(int(value))
                        elif datatype == "real":
                            values.append(float(value))
                        else:
                            values.append(str(value))
                    inserter.add_row(values)
                inserter.execute()


def relation_columns(columns: list[tuple[str, str, int, str, str, str]]) -> str:
    return "\n".join(
        f"            <column datatype='{datatype}' name='{name}' ordinal='{ordinal}' />"
        for ordinal, (name, datatype, _remote, _agg, _role, _type) in enumerate(columns)
    )


def metadata_column(
    parent: str,
    oid: str,
    name: str,
    ordinal: int,
    datatype: str,
    remote_type: int,
    aggregation: str,
    family: str | None = None,
    approx_count: int | None = None,
) -> str:
    extra = """
            <contains-null>true</contains-null>"""
    if datatype == "string":
        extra = """
            <scale>1</scale>
            <width>1073741823</width>
            <contains-null>true</contains-null>
            <collation flag='0' name='LEN_RGB' />"""
    family_xml = f"\n            <family>{family}</family>" if family else ""
    approx_xml = f"\n            <approx-count>{approx_count}</approx-count>" if approx_count is not None else ""
    return f"""          <metadata-record class='column'>
            <remote-name>{name}</remote-name>
            <remote-type>{remote_type}</remote-type>
            <local-name>[{name}]</local-name>
            <parent-name>[{parent}]</parent-name>
            <remote-alias>{name}</remote-alias>
            <ordinal>{ordinal}</ordinal>{family_xml}
            <local-type>{datatype}</local-type>
            <aggregation>{aggregation}</aggregation>{approx_xml}{extra}
            <object-id>[{oid}]</object-id>
          </metadata-record>"""


def datasource_xml(
    caption: str,
    ds_name: str,
    connection_name: str,
    filename: str,
    columns: list[tuple[str, str, int, str, str, str]],
    frame: pd.DataFrame,
) -> str:
    oid = object_id(filename)
    table = f"[{Path(filename).stem}#csv]"
    cols = relation_columns(columns)
    live_metadata = "\n".join(
        metadata_column(filename, oid, name, ordinal, datatype, remote, agg)
        for ordinal, (name, datatype, remote, agg, _role, _type) in enumerate(columns)
    )
    extract_metadata = "\n".join(
        metadata_column(
            "Extract",
            oid,
            name,
            ordinal,
            datatype,
            remote,
            agg,
            family=filename,
            approx_count=int(frame[name].nunique(dropna=True)),
        )
        for ordinal, (name, datatype, remote, agg, _role, _type) in enumerate(columns)
    )
    field_cols = "\n".join(
        f"      <column caption='{name.replace('_', ' ').title()}' datatype='{datatype}' name='[{name}]' role='{role}' type='{field_type}' />"
        for name, datatype, _remote, _agg, role, field_type in columns
    )
    hyper_name = f"{Path(filename).stem}.hyper"
    updated = datetime.now().strftime("%m/%d/%Y %I:%M:%S %p")
    return f"""    <datasource caption='{caption}' inline='true' name='{ds_name}' version='18.1'>
      <connection class='federated'>
        <named-connections>
          <named-connection caption='{caption}' name='{connection_name}'>
            <connection class='textscan' directory='Data' filename='{filename}' password='' server='' />
          </named-connection>
        </named-connections>
        <relation connection='{connection_name}' name='{filename}' table='{table}' type='table'>
          <columns character-set='UTF-8' header='yes' locale='en_US'>
{cols}
          </columns>
        </relation>
        <metadata-records>
          <metadata-record class='capability'>
            <remote-name />
            <remote-type>0</remote-type>
            <parent-name>[{filename}]</parent-name>
            <remote-alias />
            <aggregation>Count</aggregation>
            <contains-null>true</contains-null>
            <attributes>
              <attribute datatype='string' name='character-set'>&quot;UTF-8&quot;</attribute>
              <attribute datatype='string' name='collation'>&quot;en_US&quot;</attribute>
              <attribute datatype='string' name='field-delimiter'>&quot;,&quot;</attribute>
              <attribute datatype='string' name='header-row'>&quot;true&quot;</attribute>
              <attribute datatype='string' name='locale'>&quot;en_US&quot;</attribute>
              <attribute datatype='string' name='single-char'>&quot;&quot;</attribute>
            </attributes>
          </metadata-record>
{live_metadata}
        </metadata-records>
      </connection>
      <aliases enabled='yes' />
      <column caption='{filename}' datatype='table' name='[__tableau_internal_object_id__].[{oid}]' role='measure' type='quantitative' />
{field_cols}
      <extract count='-1' enabled='true' object-id='' units='records' user-specific='false'>
        <connection access_mode='readonly' author-locale='en_US' class='hyper' dbname='Data/Extracts/{hyper_name}' default-settings='hyper' schema='Extract' sslmode='' tablename='Extract' update-time='{updated}' username='tableau_internal_user'>
          <relation name='Extract' table='[Extract].[Extract]' type='table' />
          <metadata-records>
{extract_metadata}
          </metadata-records>
        </connection>
      </extract>
      <layout dim-ordering='alphabetic' measure-ordering='alphabetic' show-structure='true' />
      <semantic-values>
        <semantic-value key='[Country].[Name]' value='&quot;Ireland&quot;' />
      </semantic-values>
      <object-graph>
        <objects>
          <object caption='{filename}' id='{oid}'>
            <properties context=''>
              <relation connection='{connection_name}' name='{filename}' table='{table}' type='table'>
                <columns character-set='UTF-8' header='yes' locale='en_US'>
{cols}
                </columns>
              </relation>
            </properties>
            <properties context='extract'>
              <relation name='Extract' table='[Extract].[Extract]' type='table' />
            </properties>
          </object>
        </objects>
      </object-graph>
    </datasource>"""


def worksheet_window(name: str, uuid: str) -> str:
    return f"""    <window class='worksheet' name='{name}'>
      <cards>
        <edge name='left'>
          <strip size='160'>
            <card type='pages' />
            <card type='filters' />
            <card type='marks' />
          </strip>
        </edge>
        <edge name='top'>
          <strip size='2147483647'>
            <card type='columns' />
          </strip>
          <strip size='2147483647'>
            <card type='rows' />
          </strip>
          <strip size='31'>
            <card type='title' />
          </strip>
        </edge>
      </cards>
      <simple-id uuid='{uuid}' />
    </window>"""


def workbook_xml(frames: dict[str, pd.DataFrame], specs: dict[str, list[tuple[str, str, int, str, str, str]]]) -> str:
    national_ds = "federated.rentnational1"
    region_ds = "federated.rentregion001"
    county_ds = "federated.rentcounty001"
    afford_ds = "federated.rentafford001"

    national = datasource_xml("National rent", national_ds, "textscan.national", "national.csv", specs["national.csv"], frames["national.csv"])
    region = datasource_xml("Regional new rents", region_ds, "textscan.region", "region.csv", specs["region.csv"], frames["region.csv"])
    county = datasource_xml("County rents", county_ds, "textscan.county", "county.csv", specs["county.csv"], frames["county.csv"])
    afford = datasource_xml("Rent share of pay", afford_ds, "textscan.afford", "affordability.csv", specs["affordability.csv"], frames["affordability.csv"])

    return f"""<?xml version='1.0' encoding='utf-8' ?>

<!-- build 20263.26.1214.1327                               -->
<workbook original-version='18.1' source-build='2026.3.3 (20263.26.1214.1327)' source-platform='win' version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>
  <document-format-change-manifest>
    <AccessibleZoneTabOrder />
    <AnimationOnByDefault />
    <MarkAnimation />
    <ObjectModelEncapsulateLegacy />
    <ObjectModelExtractV2 />
    <ObjectModelTableType />
    <SchemaViewerObjectModel />
    <SheetIdentifierTracking />
    <VConnDownstreamExtractsWithWarnings />
    <WindowsPersistSimpleIdentifiers />
  </document-format-change-manifest>
  <preferences>
    <preference name='ui.encoding.shelf.height' value='24' />
    <preference name='ui.shelf.height' value='26' />
  </preferences>
  <datasources>
{national}
{region}
{county}
{afford}
  </datasources>
  <worksheets>
    <worksheet name='New and existing rents'>
      <table>
        <view>
          <datasources>
            <datasource caption='National rent' name='{national_ds}' />
          </datasources>
          <datasource-dependencies datasource='{national_ds}'>
            <column caption='Quarter' datatype='string' name='[quarter]' role='dimension' type='nominal' />
            <column-instance column='[quarter]' derivation='None' name='[none:quarter:nk]' pivot='key' type='nominal' />
            <column caption='Tenancy Type' datatype='string' name='[tenancy_type]' role='dimension' type='nominal' />
            <column-instance column='[tenancy_type]' derivation='None' name='[none:tenancy_type:nk]' pivot='key' type='nominal' />
            <column caption='Standardised Rent Eur' datatype='real' name='[standardised_rent_eur]' role='measure' type='quantitative' />
            <column-instance column='[standardised_rent_eur]' derivation='Sum' name='[sum:standardised_rent_eur:qk]' pivot='key' type='quantitative' />
          </datasource-dependencies>
          <aggregation value='true' />
        </view>
        <style />
        <panes>
          <pane selection-relaxation-option='selection-relaxation-allow'>
            <view>
              <breakdown value='auto' />
            </view>
            <mark class='Line' />
            <encodings>
              <color column='[{national_ds}].[none:tenancy_type:nk]' />
            </encodings>
          </pane>
        </panes>
        <rows>[{national_ds}].[sum:standardised_rent_eur:qk]</rows>
        <cols>[{national_ds}].[none:quarter:nk]</cols>
      </table>
      <simple-id uuid='{{11111111-1111-1111-1111-111111111111}}' />
    </worksheet>
    <worksheet name='Regional new rents'>
      <table>
        <view>
          <datasources>
            <datasource caption='Regional new rents' name='{region_ds}' />
          </datasources>
          <datasource-dependencies datasource='{region_ds}'>
            <column caption='Quarter' datatype='string' name='[quarter]' role='dimension' type='nominal' />
            <column-instance column='[quarter]' derivation='None' name='[none:quarter:nk]' pivot='key' type='nominal' />
            <column caption='Region' datatype='string' name='[region]' role='dimension' type='nominal' />
            <column-instance column='[region]' derivation='None' name='[none:region:nk]' pivot='key' type='nominal' />
            <column caption='Standardised Rent Eur' datatype='real' name='[standardised_rent_eur]' role='measure' type='quantitative' />
            <column-instance column='[standardised_rent_eur]' derivation='Sum' name='[sum:standardised_rent_eur:qk]' pivot='key' type='quantitative' />
          </datasource-dependencies>
          <aggregation value='true' />
        </view>
        <style />
        <panes>
          <pane selection-relaxation-option='selection-relaxation-allow'>
            <view>
              <breakdown value='auto' />
            </view>
            <mark class='Line' />
            <encodings>
              <color column='[{region_ds}].[none:region:nk]' />
            </encodings>
          </pane>
        </panes>
        <rows>[{region_ds}].[sum:standardised_rent_eur:qk]</rows>
        <cols>[{region_ds}].[none:quarter:nk]</cols>
      </table>
      <simple-id uuid='{{22222222-2222-2222-2222-222222222222}}' />
    </worksheet>
    <worksheet name='County new rents'>
      <table>
        <view>
          <datasources>
            <datasource caption='County rents' name='{county_ds}' />
          </datasources>
          <datasource-dependencies datasource='{county_ds}'>
            <column caption='County' datatype='string' name='[county]' role='dimension' type='nominal' />
            <column-instance column='[county]' derivation='None' name='[none:county:nk]' pivot='key' type='nominal' />
            <column caption='New Rent Eur' datatype='real' name='[new_rent_eur]' role='measure' type='quantitative' />
            <column-instance column='[new_rent_eur]' derivation='Sum' name='[sum:new_rent_eur:qk]' pivot='key' type='quantitative' />
          </datasource-dependencies>
          <aggregation value='true' />
        </view>
        <style />
        <panes>
          <pane selection-relaxation-option='selection-relaxation-allow'>
            <view>
              <breakdown value='auto' />
            </view>
            <mark class='Bar' />
          </pane>
        </panes>
        <rows>[{county_ds}].[none:county:nk]</rows>
        <cols>[{county_ds}].[sum:new_rent_eur:qk]</cols>
      </table>
      <simple-id uuid='{{33333333-3333-3333-3333-333333333333}}' />
    </worksheet>
    <worksheet name='Rent share of pay'>
      <table>
        <view>
          <datasources>
            <datasource caption='Rent share of pay' name='{afford_ds}' />
          </datasources>
          <datasource-dependencies datasource='{afford_ds}'>
            <column caption='Quarter' datatype='string' name='[quarter]' role='dimension' type='nominal' />
            <column-instance column='[quarter]' derivation='None' name='[none:quarter:nk]' pivot='key' type='nominal' />
            <column caption='Tenancy Type' datatype='string' name='[tenancy_type]' role='dimension' type='nominal' />
            <column-instance column='[tenancy_type]' derivation='None' name='[none:tenancy_type:nk]' pivot='key' type='nominal' />
            <column caption='Rent Share' datatype='real' name='[rent_share]' role='measure' type='quantitative' />
            <column-instance column='[rent_share]' derivation='Sum' name='[sum:rent_share:qk]' pivot='key' type='quantitative' />
          </datasource-dependencies>
          <aggregation value='true' />
        </view>
        <style />
        <panes>
          <pane selection-relaxation-option='selection-relaxation-allow'>
            <view>
              <breakdown value='auto' />
            </view>
            <mark class='Line' />
            <encodings>
              <color column='[{afford_ds}].[none:tenancy_type:nk]' />
            </encodings>
          </pane>
        </panes>
        <rows>[{afford_ds}].[sum:rent_share:qk]</rows>
        <cols>[{afford_ds}].[none:quarter:nk]</cols>
      </table>
      <simple-id uuid='{{44444444-4444-4444-4444-444444444444}}' />
    </worksheet>
  </worksheets>
  <dashboards>
    <dashboard enable-sort-zone-taborder='true' name='Ireland Rent and Affordability Monitor'>
      <style />
      <size maxheight='980' maxwidth='1400' minheight='980' minwidth='1400' />
      <zones>
        <zone h='100000' id='4' type-v2='layout-basic' w='100000' x='0' y='0'>
          <zone h='46000' id='5' param='horz' type-v2='layout-flow' w='98400' x='800' y='1000'>
            <zone h='46000' id='3' name='New and existing rents' w='49200' x='800' y='1000'>
              <zone-style>
                <format attr='border-color' value='#000000' />
                <format attr='border-style' value='none' />
                <format attr='border-width' value='0' />
                <format attr='margin' value='4' />
              </zone-style>
            </zone>
            <zone h='46000' id='6' name='Regional new rents' w='49200' x='50000' y='1000'>
              <zone-style>
                <format attr='border-color' value='#000000' />
                <format attr='border-style' value='none' />
                <format attr='border-width' value='0' />
                <format attr='margin' value='4' />
              </zone-style>
            </zone>
          </zone>
          <zone h='50000' id='7' param='horz' type-v2='layout-flow' w='98400' x='800' y='48000'>
            <zone h='50000' id='8' name='County new rents' w='49200' x='800' y='48000'>
              <zone-style>
                <format attr='border-color' value='#000000' />
                <format attr='border-style' value='none' />
                <format attr='border-width' value='0' />
                <format attr='margin' value='4' />
              </zone-style>
            </zone>
            <zone h='50000' id='9' name='Rent share of pay' w='49200' x='50000' y='48000'>
              <zone-style>
                <format attr='border-color' value='#000000' />
                <format attr='border-style' value='none' />
                <format attr='border-width' value='0' />
                <format attr='margin' value='4' />
              </zone-style>
            </zone>
          </zone>
          <zone-style>
            <format attr='border-color' value='#000000' />
            <format attr='border-style' value='none' />
            <format attr='border-width' value='0' />
            <format attr='margin' value='8' />
          </zone-style>
        </zone>
      </zones>
      <simple-id uuid='{{55555555-5555-5555-5555-555555555555}}' />
    </dashboard>
  </dashboards>
  <windows source-height='30'>
{worksheet_window('New and existing rents', '{66666666-6666-6666-6666-666666666666}')}
{worksheet_window('Regional new rents', '{77777777-7777-7777-7777-777777777777}')}
{worksheet_window('County new rents', '{88888888-8888-8888-8888-888888888888}')}
{worksheet_window('Rent share of pay', '{99999999-9999-9999-9999-999999999999}')}
    <window class='dashboard' maximized='true' name='Ireland Rent and Affordability Monitor'>
      <viewpoints>
        <viewpoint name='New and existing rents' />
        <viewpoint name='Regional new rents' />
        <viewpoint name='County new rents' />
        <viewpoint name='Rent share of pay' />
      </viewpoints>
      <active id='3' />
      <simple-id uuid='{{AAAAAAAA-AAAA-AAAA-AAAA-AAAAAAAAAAAA}}' />
    </window>
  </windows>
</workbook>
"""


def main() -> None:
    specs = {
        "national.csv": [
            ("quarter", "string", 129, "Count", "dimension", "nominal"),
            ("tenancy_type", "string", 129, "Count", "dimension", "nominal"),
            ("standardised_rent_eur", "real", 5, "Sum", "measure", "quantitative"),
            ("yoy_pct", "real", 5, "Sum", "measure", "quantitative"),
        ],
        "region.csv": [
            ("quarter", "string", 129, "Count", "dimension", "nominal"),
            ("region", "string", 129, "Count", "dimension", "nominal"),
            ("standardised_rent_eur", "real", 5, "Sum", "measure", "quantitative"),
            ("yoy_pct", "real", 5, "Sum", "measure", "quantitative"),
        ],
        "county.csv": [
            ("county", "string", 129, "Count", "dimension", "nominal"),
            ("new_rent_eur", "real", 5, "Sum", "measure", "quantitative"),
            ("existing_rent_eur", "real", 5, "Sum", "measure", "quantitative"),
            ("new_yoy_pct", "real", 5, "Sum", "measure", "quantitative"),
            ("new_rent_share", "real", 5, "Sum", "measure", "quantitative"),
        ],
        "affordability.csv": [
            ("quarter", "string", 129, "Count", "dimension", "nominal"),
            ("tenancy_type", "string", 129, "Count", "dimension", "nominal"),
            ("standardised_rent_eur", "real", 5, "Sum", "measure", "quantitative"),
            ("monthly_earnings_eur", "real", 5, "Sum", "measure", "quantitative"),
            ("rent_share", "real", 5, "Sum", "measure", "quantitative"),
        ],
    }
    frames = prepare_csvs()
    for filename, columns in specs.items():
        write_hyper(frames[filename], columns, EXTRACT_DIR / f"{Path(filename).stem}.hyper")

    twb_path = OUT / "Ireland Rent and Affordability Monitor.twb"
    twbx_path = OUT / "Ireland Rent and Affordability Monitor.twbx"
    twb_path.write_text(workbook_xml(frames, specs), encoding="utf-8")
    if twbx_path.exists():
        twbx_path.unlink()
    with zipfile.ZipFile(twbx_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(twb_path, twb_path.name)
        for csv_path in sorted(DATA_DIR.glob("*.csv")):
            archive.write(csv_path, f"Data/{csv_path.name}")
        for hyper_path in sorted(EXTRACT_DIR.glob("*.hyper")):
            archive.write(hyper_path, f"Data/Extracts/{hyper_path.name}")
    print(twbx_path)


if __name__ == "__main__":
    main()
