import json
import os
import subprocess

from superset.app import create_app


def run_cli(command, ignore_error=False):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout.strip())
    if result.stderr:
        print(result.stderr.strip())
    if result.returncode != 0 and not ignore_error:
        raise RuntimeError(f"Command failed: {' '.join(command)}")


def ensure_database(db, Database):
    ch_user = os.environ["CLICKHOUSE_USER"]
    ch_password = os.environ["CLICKHOUSE_PASSWORD"]
    ch_host = os.environ.get("CLICKHOUSE_HOST", "clickhouse")
    ch_port = os.environ.get("CLICKHOUSE_PORT", "8123")
    uri = f"clickhousedb+connect://{ch_user}:{ch_password}@{ch_host}:{ch_port}/pickem"
    database = db.session.query(Database).filter_by(database_name="ClickHouse Pickem").first()
    if database is None:
        database = Database(
            database_name="ClickHouse Pickem",
            sqlalchemy_uri=uri,
            expose_in_sqllab=True,
            allow_run_async=False,
            allow_ctas=False,
            allow_cvas=False,
            allow_dml=False,
        )
        db.session.add(database)
    else:
        database.sqlalchemy_uri = uri
        database.expose_in_sqllab = True
        database.allow_run_async = False
    db.session.commit()
    return database


def ensure_dataset(db, SqlaTable, database, table_name, dttm_col):
    dataset = (
        db.session.query(SqlaTable)
        .filter_by(database_id=database.id, schema="pickem", table_name=table_name)
        .first()
    )
    if dataset is None:
        dataset = SqlaTable(
            table_name=table_name,
            schema="pickem",
            database=database,
        )
        db.session.add(dataset)
        db.session.commit()
    dataset.fetch_metadata()
    dataset.main_dttm_col = dttm_col
    db.session.commit()
    return dataset


def ensure_chart(db, Slice, dataset, slice_name, viz_type, params):
    params_with_ds = dict(params)
    params_with_ds["datasource"] = f"{dataset.id}__table"
    params_with_ds["viz_type"] = viz_type
    chart = db.session.query(Slice).filter_by(slice_name=slice_name).first()
    if chart is None:
        chart = Slice(
            slice_name=slice_name,
            viz_type=viz_type,
            datasource_id=dataset.id,
            datasource_type="table",
            params=json.dumps(params_with_ds, ensure_ascii=False),
        )
        db.session.add(chart)
    else:
        chart.viz_type = viz_type
        chart.datasource_id = dataset.id
        chart.datasource_type = "table"
        chart.params = json.dumps(params_with_ds, ensure_ascii=False)
    db.session.commit()
    return chart


def build_position_json(charts):
    kpi_total, kpi_odds, ts_pickems, bar_regions, table_teams = charts
    return {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {
            "type": "ROOT",
            "id": "ROOT_ID",
            "children": ["GRID_ID"],
        },
        "GRID_ID": {
            "type": "GRID",
            "id": "GRID_ID",
            "children": ["ROW-KPI", "ROW-TS", "ROW-BOTTOM"],
            "parents": ["ROOT_ID"],
        },
        "HEADER_ID": {
            "type": "HEADER",
            "id": "HEADER_ID",
            "meta": {"text": "CS2 Major Pick'Em — Real-Time Analytics"},
        },
        "ROW-KPI": {
            "type": "ROW",
            "id": "ROW-KPI",
            "children": ["CHART-KPI-TOTAL", "CHART-KPI-ODDS"],
            "parents": ["ROOT_ID", "GRID_ID"],
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        },
        "ROW-TS": {
            "type": "ROW",
            "id": "ROW-TS",
            "children": ["CHART-TS"],
            "parents": ["ROOT_ID", "GRID_ID"],
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        },
        "ROW-BOTTOM": {
            "type": "ROW",
            "id": "ROW-BOTTOM",
            "children": ["CHART-BAR", "CHART-TABLE"],
            "parents": ["ROOT_ID", "GRID_ID"],
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        },
        "CHART-KPI-TOTAL": {
            "type": "CHART",
            "id": "CHART-KPI-TOTAL",
            "children": [],
            "parents": ["ROOT_ID", "GRID_ID", "ROW-KPI"],
            "meta": {
                "width": 6,
                "height": 28,
                "chartId": kpi_total.id,
                "sliceName": kpi_total.slice_name,
            },
        },
        "CHART-KPI-ODDS": {
            "type": "CHART",
            "id": "CHART-KPI-ODDS",
            "children": [],
            "parents": ["ROOT_ID", "GRID_ID", "ROW-KPI"],
            "meta": {
                "width": 6,
                "height": 28,
                "chartId": kpi_odds.id,
                "sliceName": kpi_odds.slice_name,
            },
        },
        "CHART-TS": {
            "type": "CHART",
            "id": "CHART-TS",
            "children": [],
            "parents": ["ROOT_ID", "GRID_ID", "ROW-TS"],
            "meta": {
                "width": 12,
                "height": 50,
                "chartId": ts_pickems.id,
                "sliceName": ts_pickems.slice_name,
            },
        },
        "CHART-BAR": {
            "type": "CHART",
            "id": "CHART-BAR",
            "children": [],
            "parents": ["ROOT_ID", "GRID_ID", "ROW-BOTTOM"],
            "meta": {
                "width": 6,
                "height": 54,
                "chartId": bar_regions.id,
                "sliceName": bar_regions.slice_name,
            },
        },
        "CHART-TABLE": {
            "type": "CHART",
            "id": "CHART-TABLE",
            "children": [],
            "parents": ["ROOT_ID", "GRID_ID", "ROW-BOTTOM"],
            "meta": {
                "width": 6,
                "height": 54,
                "chartId": table_teams.id,
                "sliceName": table_teams.slice_name,
            },
        },
    }


def build_json_metadata(ds_mv_pickems, ds_summary):
    return {
        "color_scheme": "supersetColors",
        "refresh_frequency": 10,
        "timed_refresh_immune_slices": [],
        "expanded_slices": {},
        "cross_filters_enabled": True,
        "native_filter_configuration": [
            {
                "id": "NATIVE_FILTER-STAGE",
                "name": "Стадия мейджора",
                "filterType": "filter_select",
                "targets": [
                    {
                        "datasetId": ds_mv_pickems.id,
                        "column": {"name": "stage"},
                    }
                ],
                "defaultDataMask": {
                    "extraFormData": {},
                    "filterState": {},
                    "ownState": {},
                },
                "controlValues": {
                    "enableEmptyFilter": False,
                    "defaultToFirstItem": False,
                    "multiSelect": True,
                    "searchAllOptions": False,
                    "inverseSelection": False,
                },
                "cascadeParentIds": [],
                "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
                "type": "NATIVE_FILTER",
                "description": "",
            },
            {
                "id": "NATIVE_FILTER-REGION",
                "name": "Регион игрока",
                "filterType": "filter_select",
                "targets": [
                    {
                        "datasetId": ds_summary.id,
                        "column": {"name": "region"},
                    }
                ],
                "defaultDataMask": {
                    "extraFormData": {},
                    "filterState": {},
                    "ownState": {},
                },
                "controlValues": {
                    "enableEmptyFilter": False,
                    "defaultToFirstItem": False,
                    "multiSelect": True,
                    "searchAllOptions": False,
                    "inverseSelection": False,
                },
                "cascadeParentIds": [],
                "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
                "type": "NATIVE_FILTER",
                "description": "",
            },
            {
                "id": "NATIVE_FILTER-TIME",
                "name": "Период времени",
                "filterType": "filter_time",
                "targets": [{}],
                "defaultDataMask": {
                    "extraFormData": {},
                    "filterState": {},
                    "ownState": {},
                },
                "controlValues": {},
                "cascadeParentIds": [],
                "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
                "type": "NATIVE_FILTER",
                "description": "",
            },
        ],
    }


def setup_assets():
    app = create_app()
    with app.app_context():
        from superset.connectors.sqla.models import SqlaTable
        from superset.extensions import db
        from superset.models.core import Database
        from superset.models.dashboard import Dashboard
        from superset.models.slice import Slice

        database = ensure_database(db, Database)
        ds_mv_pickems = ensure_dataset(db, SqlaTable, database, "pickems_per_minute", "minute")
        ds_mv_teams = ensure_dataset(db, SqlaTable, database, "team_prediction_minute_view", "minute")
        ds_summary = ensure_dataset(db, SqlaTable, database, "pickem_summary", "timestamp")

        kpi_total = ensure_chart(
            db,
            Slice,
            ds_mv_pickems,
            "Всего пикемов (MV Real-Time)",
            "big_number_total",
            {
                "metric": {
                    "expressionType": "SIMPLE",
                    "column": {"column_name": "pickems_count"},
                    "aggregate": "SUM",
                    "label": "Всего пикемов",
                },
                "adhoc_filters": [
                    {
                        "clause": "WHERE",
                        "comparator": "No filter",
                        "expressionType": "SIMPLE",
                        "operator": "TEMPORAL_RANGE",
                        "subject": "minute",
                    }
                ],
                "header_font_size": 0.4,
                "subheader_font_size": 0.15,
                "y_axis_format": ",d",
                "subheader": "Агрегат из Materialized View",
            },
        )

        kpi_odds = ensure_chart(
            db,
            Slice,
            ds_summary,
            "Средний риск (кэф) пикема",
            "big_number_total",
            {
                "metric": {
                    "expressionType": "SIMPLE",
                    "column": {"column_name": "avg_odds"},
                    "aggregate": "AVG",
                    "label": "Средний кэф пикема",
                },
                "adhoc_filters": [
                    {
                        "clause": "WHERE",
                        "comparator": "No filter",
                        "expressionType": "SIMPLE",
                        "operator": "TEMPORAL_RANGE",
                        "subject": "timestamp",
                    }
                ],
                "header_font_size": 0.4,
                "subheader_font_size": 0.15,
                "y_axis_format": ".2f",
                "subheader": "Пикем как целое (10 прогнозов)",
            },
        )

        ts_pickems = ensure_chart(
            db,
            Slice,
            ds_mv_pickems,
            "Поток пикемов по времени (MV Real-Time)",
            "echarts_timeseries_line",
            {
                "x_axis": "minute",
                "time_grain_sqla": "PT15M",
                "metrics": [
                    {
                        "expressionType": "SIMPLE",
                        "column": {"column_name": "pickems_count"},
                        "aggregate": "SUM",
                        "label": "Пикемов",
                    }
                ],
                "groupby": ["stage"],
                "adhoc_filters": [
                    {
                        "clause": "WHERE",
                        "comparator": "No filter",
                        "expressionType": "SIMPLE",
                        "operator": "TEMPORAL_RANGE",
                        "subject": "minute",
                    }
                ],
                "area": True,
                "opacity": 0.25,
                "show_legend": True,
                "rich_tooltip": True,
                "row_limit": 10000,
                "color_scheme": "supersetColors",
            },
        )

        bar_regions = ensure_chart(
            db,
            Slice,
            ds_summary,
            "Пикемы по регионам и уровню Premier",
            "echarts_timeseries_bar",
            {
                "x_axis": "region",
                "metrics": [
                    {
                        "expressionType": "SIMPLE",
                        "column": {"column_name": "pickem_id"},
                        "aggregate": "COUNT",
                        "label": "Пикемов",
                    }
                ],
                "groupby": ["rating_tier"],
                "adhoc_filters": [
                    {
                        "clause": "WHERE",
                        "comparator": "No filter",
                        "expressionType": "SIMPLE",
                        "operator": "TEMPORAL_RANGE",
                        "subject": "timestamp",
                    }
                ],
                "stack": "Stack",
                "show_legend": True,
                "order_desc": True,
                "row_limit": 100,
                "color_scheme": "supersetColors",
            },
        )

        table_teams = ensure_chart(
            db,
            Slice,
            ds_mv_teams,
            "Топ-15 команд по прогнозам (MV Real-Time)",
            "table",
            {
                "query_mode": "aggregate",
                "groupby": ["team_name", "prediction_type"],
                "metrics": [
                    {
                        "expressionType": "SIMPLE",
                        "column": {"column_name": "picks_count"},
                        "aggregate": "SUM",
                        "label": "Прогнозов",
                    },
                    {
                        "expressionType": "SIMPLE",
                        "column": {"column_name": "avg_odds"},
                        "aggregate": "AVG",
                        "label": "Средний кэф",
                    },
                    {
                        "expressionType": "SIMPLE",
                        "column": {"column_name": "max_odds"},
                        "aggregate": "MAX",
                        "label": "Макс кэф",
                    },
                ],
                "adhoc_filters": [
                    {
                        "clause": "WHERE",
                        "comparator": "No filter",
                        "expressionType": "SIMPLE",
                        "operator": "TEMPORAL_RANGE",
                        "subject": "minute",
                    }
                ],
                "order_desc": True,
                "row_limit": 15,
                "include_search": True,
                "show_cell_bars": True,
                "table_timestamp_format": "smart_date",
            },
        )

        charts = [kpi_total, kpi_odds, ts_pickems, bar_regions, table_teams]
        slug = "cs2-pickem-analytics"
        dashboard = db.session.query(Dashboard).filter_by(slug=slug).first()
        position_json = json.dumps(build_position_json(charts), ensure_ascii=False)
        json_metadata = json.dumps(build_json_metadata(ds_mv_pickems, ds_summary), ensure_ascii=False)
        if dashboard is None:
            dashboard = Dashboard(
                dashboard_title="CS2 Major Pick'Em — Real-Time Analytics",
                slug=slug,
                published=True,
                position_json=position_json,
                json_metadata=json_metadata,
                slices=charts,
            )
            db.session.add(dashboard)
        else:
            dashboard.dashboard_title = "CS2 Major Pick'Em — Real-Time Analytics"
            dashboard.published = True
            dashboard.position_json = position_json
            dashboard.json_metadata = json_metadata
            dashboard.slices = charts
        db.session.commit()
        print(f"Superset инициализирован: БД '{database.database_name}', дашборд '/superset/dashboard/{slug}/'")


def main():
    run_cli(["superset", "db", "upgrade"])
    run_cli(
        [
            "superset",
            "fab",
            "create-admin",
            "--username",
            os.environ["SUPERSET_ADMIN_USER"],
            "--firstname",
            "Admin",
            "--lastname",
            "User",
            "--email",
            os.environ["SUPERSET_ADMIN_EMAIL"],
            "--password",
            os.environ["SUPERSET_ADMIN_PASSWORD"],
        ],
        ignore_error=True,
    )
    run_cli(["superset", "init"])
    setup_assets()


if __name__ == "__main__":
    main()
